# Data contracts (v2)

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/` (`sites/<country>/data/` for a country
other than the US, see `pipeline/countries`). Change a contract here first, then on both sides. All coordinates are
**map km**: the country's equal-area projection (Albers for the US, Lambert azimuthal for Spain; world.json
`country.projection`), origin top-left, y **down** (see `pipeline/core/geo.py`).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown".
**Land rows** (DECISIONS A467): a file with one row per land hex stores no list of its cells. Row k is the hex
`land_cells(owner)[k]` (`pipeline/core/hexgrid.py`) ⇄ `landCells(owner)[k]` (`web/js/hex.js`): the hexes with
`owner >= 0` in world.json, in index order. A land hex the builder has nothing for gets the file's empty row
(`hexgrid.on_land`), and a row off the land fails the build. A file that covers only some land hexes keeps its
`cells` (clima.json, sismo.json and others).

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
* **Languages.** A country published in several languages (`Country.locales`, Spain: es, en) writes every generated
  text as a `core.lang.Text` (`tr(es, en)`); `write_web` puts the first language in `<name>.json` and an overlay
  `<name>.<lang>.json` beside it for each other language, with only the strings that differ at the same path (list
  indices as object keys) and nothing else, even when empty (`{}`). A plain string is the same in every language (a
  proper name, a code). `load_web(name, texts=True)` joins the overlays back for a builder that rewrites a file;
  web/js/app/data.js lays the chosen language's overlay over each file it loads. The US writes no overlays.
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
  "grid": {"radius": 25, "cols": 117, "rows": 90},
  "width": 5002.0, "height": 3301.7, "margin": 200,
  "owner":  [int],   // -1 water, -2 foreign land (Canada, Mexico, the Caribbean), >=0 index into states
  "county": [int],   // index into counties, -1 if none
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the hex's ETOPO samples below sea
                     // level (its depth, <= 0); lakes: min(mean, 0); -4000 where ETOPO has no samples
  "elev_max": [int], // optional: metres, the highest land sample in the hex (0 for water); the art uses it for snow
  "water":  [int],   // 0 land, 1 ocean, 2 coast (next to land or shallower than 200 m), 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks (alpine). 0 for water. A hex whose lower 60% of land
                     // samples is flat lowland (spread < 60 m, under 400 m) is eased one class (valley floors)
  "cover":  [int],   // land-cover id (see tables.cover). 0 = unknown/none (water, foreign land outside NLCD)
  "pct": {           // share of the cell's land samples, 0..100 ints (US cells; 0 elsewhere)
    "forest": [int], "crop": [int], "pasture": [int], "grass": [int], "shrub": [int],
    "wetland": [int], "developed": [int]
  },
  "tables": {
    "water":  [{"id": 0, "name": "Land"}, {"id": 1, "name": "Ocean", "color": "#1b4266", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Flat", "rule": "..."}, ...],
    "cover":  [{"id": 1, "key": "forest_deciduous", "name": "Deciduous forest", "color": "#4f7a35", "nlcd": [41], "rule": "..."}, ...]
  },
  "states":   [{"fips": "01", "abbr": "AL", "name": "Alabama"}],
  "counties": [{"geoid": "01001", "name": "Autauga County"}],
  "rivers":   [{"name": "Mississippi", "rank": 1, "pts": [x0, y0, x1, y1, ...]}],  // clipped to the map; no lake centerlines
  "country": {       // optional (absent in the original usaciv data, which the browser treats as the United States)
    "id": "us", "name": "United States", "product": "usaciv", "site_url": "karpathy.ai/usaciv",
    "lang": "en", "locale": "en-US", "currency": "USD", "capital_city": "47900",
    "levels": {"region": {"one": "State", "many": "States"}, "unit": {"one": "County", "many": "Counties"},
               "metro": {"one": "Metro", "many": "Metros"}},
    "projection": {"kind": "albers", "lat1": 29.5, "lat2": 45.5, "lat0": 37.5, "lon0": -96.0, "radius_km": 6371.0088,
                   "min_x": -2350.1, "max_y": 1559.2, "margin": 200.0}
    // Spain: {"kind": "laea", "lat0": 40.0, "lon0": -3.7, "radius_km": …, "min_x", "max_y", "margin",
    //         "insets": [{"name": "Canarias", "lon": [w, e], "lat": [s, n], "dx": km, "dy": km, "box": [x0, y0, x1, y1]}]}
  }
}
```

`version` stays 2 with `country`: the block is additive, so the original data stay valid.
`country.projection` is the projection the pipeline used (`pipeline/core/geo.py` `to_web()` + `MapProjection.to_dict()`);
`web/js/geo.js` inverts it. Map km → projection plane: `X = x + min_x - margin`, `Y = max_y + margin - y` (y up). An
inset shifts the points inside its lon/lat window by `(dx, dy)` in that plane; `box` is the shifted window's extent, so
a point inside `box` is shifted back before inverting. For other countries `states` holds the regions (provinces:
`fips` = INE province code, `abbr` = ISO 3166-2 code) and `counties` the units (municipalities: `geoid` = INE code):
the US keys, with ids in the same format.

Cover ids (fixed): 0 none · 1 forest_deciduous · 2 forest_evergreen · 3 forest_mixed · 4 scrub (scrub & desert) ·
5 grassland · 6 pasture · 7 cropland · 8 wetland · 9 urban · 10 barren · 11 ice.
Dominant cover per cell = the largest group among its land samples. A cell is **urban** if NLCD 22+23+24 (developed
low/med/high) ≥ 30% of land samples. NLCD 21 (developed open space) counts toward grassland.

## cities.json

A list sorted by population, descending:

```jsonc
{
  "id": "35620",                  // 5-digit CBSA code
  "name": "New York", "full": "New York-Newark-Jersey City, NY-NJ Metro Area",
  "states": ["NY", "NJ"], "metro": true, "capital": false,   // capital: the national capital (Washington)
  "x": 3912.1, "y": 1100.4,       // principal city's true position (map km)
  "cell": 4567,                   // land cell (owner >= 0), unique per city where possible; banners anchor here
  "population": 20112448, "employed": 9876543,
  "yields": {"food": 15523, "production": 1059252, "gold": 2.1e12, "science": 1470849, "culture": 252479},  // any may be null
  "jobs": {"agriculture": 123, "...": null},
  "median_income": 98000, "median_rent": 1700, "home_value": 650000, "unemployment": 0.0578, "rent_burden": 0.227,
  "gdp": 2.1e12, "gdp_year": 2024,                       // BEA, current dollars; null if unavailable
  "gdp_by_industry": {"manufacturing": 1.2e11, "...": null},  // optional. BEA-withheld (D) county values are
                       // recovered from parent/sibling lines, else the parent's remainder is split in national proportions
  "gdp_undisclosed": null,          // optional: total minus the industries above when some stay null (usd), else null
  "gdp_estimated": ["utilities"],   // optional: industries whose value includes an apportioned county figure, or null
  "growth": 0.0174, "growth_years": [2021, 2025],         // population change, see below
  "counties": ["34003", "36005", "..."],                  // member county GEOIDs (OMB delineation, list 1), sorted
  "footprint": [3721, 3722, 3845, "..."],                 // US land cells of the metro, sorted (see below)
  "pop_series": {"2020": 20081935, "2021": 19708911, "...": null, "2025": 20112448},  // PEP, or null
  "ranks": {"population": 1, "gdp": 1, "gdp_per_capita": 12, "growth": 301,
            "food": 1, "production": 1, "gold": 1, "science": 1, "culture": 1},     // 1 = top; null if value null
  "peers": ["31080", "16980", "..."]                      // ids of the 5 cities closest in population
}
```

* **`footprint`**: the hexes that make up the metro on the map (City view). A US land cell (`owner >= 0`) belongs to
  a city when at least 4 of its 7 county samples (`_world.county_samples`) fall in the CBSA's member counties. The
  city's own `cell` is always included, even when it fails that test (a small metro, or a banner cell nudged away), so
  `footprint` is never empty. A cell is in at most one footprint by the majority rule, but a city's own `cell` may also
  sit in a bigger neighbour's footprint.
* **`counties`**: the CBSA's member counties from the OMB delineation (`cbsa_delineation`, list 1), the same list GDP is
  summed over. Some may be outside the map's county list (none are, today).
* **`pop_series`**: `{year (string): population}` for every year of the population-estimates vintage (2020 … latest,
  `pep_population`), on today's metro borders. A year without an estimate is `null`; the whole field is `null` when the
  CBSA is not in the estimates or its county list there differs from the delineation (the same guard as `growth`).
  These are PEP numbers, so the latest year will not equal the ACS `population`.
* **`ranks`**: rank among all cities in cities.json (metro and micro), 1 = highest, for `population`, `gdp`,
  `gdp_per_capita` (`gdp / population`), `growth` (1 = fastest growing) and each yield key. `null` where the value is
  null; non-null ranks are a permutation of 1..N, ties broken by population.
* **`peers`**: the 5 other cities whose population is closest to this one's, by ratio (|log(p / q)|), nearest first.

**Growth** (cities, states and `nation.nation`): `growth = population(end) / population(2021) - 1`, a fraction
(0.0174 = +1.74%), over `growth_years = [2021, end]`, where `end` equals nation.json `year` (the ACS year the panels
show). Both populations come from one vintage of the Census population estimates (PEP, source `pep_population`), which
estimates every year on the current (July 2023) metro delineations and with the same methods. So a city's growth is
like for like: no county added or dropped between the two years (e.g. Chicago without Kenosha County in both years,
Connecticut's planning regions back to 2020, renamed areas such as Kiryas Joel-Poughkeepsie-Newburgh), and no mix of
estimate vintages. `population` itself stays the ACS 1-year total; the two are different estimates and will not
divide exactly. The same `growth_years` is used in every file; it is null only when no estimates were fetched.
`growth` is **null** (never a guess) when:

* |growth| > 25% (a sanity cap; no area comes near it);
* for cities: the CBSA is not in the PEP metro file, or its member counties there differ from the OMB delineation
  the rest of the map uses (`cbsa_delineation`). See `pipeline/build/growth.py`.

Currently every city, every state and the nation have a rate. `check` fails if a state or the nation has none while
`growth_years` is set, if rows disagree on `growth_years`, or if it does not end at nation.json `year`.

## states.json

A list in the same order as world.json `states`, each with the same economic fields as a city (`population`, `employed`,
`yields`, `jobs`, medians, `unemployment`, `rent_burden`, `gdp`, …) plus `fips`, `abbr`, `name`,
`growth`/`growth_years` (as above), `ranks: {yieldKey: 1..49}` (1 = largest), and `label: {x, y, angle, size}` (null
for a state without hexes, i.e. DC). `label` is an optional suggested anchor for the big state name: `angle` in degrees
clockwise, `size` a suggested font height in map km, clamped to 14..110 km. The 14 km minimum can exceed very small
states (RI, DE), so the frontend should still clamp or hide those labels. The frontend may compute its own.

Also, per state:

```jsonc
"land": {"forest": 0.312, "crop": 0.204, "pasture": 0.051, "grass": 0.12, "shrub": 0.08, "wetland": 0.06,
         "developed": 0.044},   // or null (no hexes, i.e. DC)
"energy": {"unit": "MW", "total": 30530,
           "by_type": {"nuclear": 3937, "hydro": 0, "coal_plant": 0, "gas_plant": 5100, "geothermal": 0,
                       "pumped_storage": 0, "wind": 0, "solar": 7250, "battery": 4200},
           "sites": {"nuclear": 1, "hydro": 0, "...": 0},
           "note": "Only the mapped sites in resources.json ... not the state's total capacity."}
```

* **`land`**: land-cover shares as **0..1 fractions**: the mean of world.json `pct` over the state's cells
  (`owner == index`) that have land-cover samples (`cover > 0`). Keys are world.json `pct` keys. `null` for a state
  without such cells (DC).
* **`energy`**: MW summed from resources.json items whose `cell` is in the state, for every resource type with unit
  `MW` (all such types appear; `0` means no mapped site, a real zero for the map, not for the state). **It only counts
  the mapped sites above each type's threshold** (e.g. gas plants ≥ 1,500 MW, wind ≥ 500 MW per hex; see the types'
  `description`), so it is **not** the state's total generating capacity; `note` says so in plain words for the UI.
  Items count in their resources.json `state`; a site EIA files once per state (Hoover Dam, AZ + NV) is one item
  and counts in the state of its larger part. `sites` = number of mapped sites per type.
  `energy` is `null` if resources.json was not built.

Spain's provinces also carry their autonomous community, `"community": {"code": "12", "name": "Galicia"}`: `code` is
the INE community code (01–19, `pipeline/sources/es/provinces.py` `COMMUNITIES`, from INE table 69962) and `name` its
INE name in reading order («Comunidad de Madrid», «Illes Balears», «Castilla - La Mancha»), the same in both languages.
`check` accepts it on every state or on none; the US file has none.

## nation.json

```jsonc
{
  "vintage": "ACS 2025 1-year", "year": 2025,
  "gdp_vintage": "BEA CAGDP2, 2024",
  "nation": { /* same economic shape as a city */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f",
              "unit": "workers|usd", "description": "..."}],
  "industries": {"agriculture": "Agriculture, forestry, fishing & hunting"},
  "field_vintages": {"unemployment": "INE Censo anual de población …, 2024"},  // optional
  "field_sources": {"growth": "ine_padron", "y_science": "ine_imasd"}            // optional
}
```

`field_vintages` (optional) names the vintage of an economic field whose source is not the one `vintage` describes
(Spain: unemployment, household income, rent and the employed come from other sources than the Padrón), or says that
no source gives it (Spain's `home_value`), since the advisors quote it in the field's description. A field it leaves
out has `vintage`; the US nation.json has no such block.

`field_sources` (optional) gives the `sources.json` id of an advisor field (`population`, `growth`, `median_income`,
`y_<yield>`…) and of the advisor lens drawn from it (growth: `growth`; R&D personnel: `y_science`). A field it leaves
out keeps the US id the advisors name in code (`acs_1yr`, `pep_population`, `bea_gdp`); the US nation.json has no such
block. `check` fails on an id that is not in `sources.json`, as it does for a lens's `source` and `also_sources`.

## lenses.json

Produced by `pipeline/build/lenses.py`.

```jsonc
{
  "vintage": "ACS 2024 5-year",
  "groups": [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Prosperity"}, {"id": "knowledge", "name": "Knowledge"},
             {"id": "life", "name": "Daily life"}, {"id": "land", "name": "Land"}],
  "lenses": [{
    "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
    "unit": "people / km²", "format": "int|usd|pct|signed_pct|float|minutes|years|duration",   // pct: 0..1; signed_pct: a change as a fraction, shown "+5,5 %" (A389); duration: minutes, shown "2 h 36 min"
    "scale": "log|linear", "domain": [1, 2000],   // 2nd-98th percentile of the hex values, computed at build time; a lens built in the browser may also use "sqrt" (ext/sismo) "ramp": ["#..", "..."], "higher_is": "good|bad|neutral",
    "source": "acs_5yr", "description": "...",
    "values": [number|null],       // per cell; null on non-US cells
    "values_by": "state",          // optional: `values` holds one value per world.json state instead (Spain's surnames)
    "values_from": "lenses/density", // instead of `values`: they are in data/lenses/<id>.json (lens files, below)
    "note": "...",                 // optional: a short caveat the legend always shows (e.g. what a count does not measure)
    "national": 3.66,              // optional: the country's value of the measure, in the lens's units
    "national_basis": "source",    // optional (default "source"): how it was arrived at, "source|residents|hexes|hexes_land|hexes_covered|provinces_area"
    "national_unit": "...",        // optional: the unit of `national` when the lens's unit speaks of one hex
    "reference": {"value": 30, "label": "plazo legal"}   // optional: a fixed value the legend marks, e.g. a legal limit
  }]
}
```

**Lens files** (Spain; DECISIONS A178-A180, A466). lenses.json loads with the map, so a country with `lens_files`
(`pipeline/countries/base.py` `LensFiles`, opt-in; the United States has none and its lenses.json is written byte for
byte as before) keeps the values of its big lenses out of it: a lens whose `values` take more than `min_gzip` bytes
gzipped (Spain: 2 kB) and whose id is not in `eager` (Spain: `density`) is written as
`data/lenses/<id>.json`, `{"values": [number|null]}`, the same array lenses.json would hold (one value per state
for a `values_by: "state"` lens), and the lens in lenses.json says `"values_from": "lenses/<id>"` where `values` was.
The lens's `labels` and `names`, if it has them and no other lens names it in `labels_from`, go to the same file,
`{"values": [...], "labels": [...], "names": [...]}`, and leave lenses.json. Each lens file has a language overlay beside
it like any data file, `data/lenses/<id>.en.json` (`{}` for a file of numbers alone), so the page loads every lens file
the same way, through `loadData` (`web/js/app/data.js`; the page's list of data files names only the top of `data/`).
`pipeline/build/lens_files.py` writes them (and removes a file and its overlays when no lens reads it any
more); every builder reads lenses.json through `store.read_web` (`load_web`, `lens_files.load`), which puts the values,
labels and names back (the names as `lang.Text` with `texts`), so the split changes how the site downloads, not what
the builders see. In the browser, `app.lensValues(id |
lens | [ids])` fetches a file once however many ask (in parallel for a list), sets `lens.values` (spread over the hexes
for `values_by: "state"`, and `lens.labels` and `lens.names` when the file has them) and resolves with them, or null when the file failed (the next call tries again);
`app.setLens` keeps the lens on the map until the new lens's values are in, so `app.state.lens` always has them, and
`app.lensLoading` is the lens on its way (`web/js/app/lensValues.js`). An extension that reads the values of a lens it
does not show awaits `app.lensValues` first. A file of numbers in a folder of `data/` that is not a lens (`elecciones_cuotas/<id>`) comes
through `app.loadNumbers(path)`: no language overlay, one request per path, null when it fails (the next call asks
again). `lens_files.check` fails a missing file or overlay, a file or overlay no lens reads, a file
that is not `{values: [...]}` (with `labels` and `names` lists or without), labels or names in both the file and
lenses.json, labels in the file whose names stayed in lenses.json, a file over `file_gzip` gzipped (Spain: 60 kB) or over Cloudflare's 25 MiB, a lens left
in lenses.json that the rule sends to a file (a stale build), and lenses.json or its overlays over `budget` gzipped
(Spain: 450 and 90 kB).

**The country's own figure** (optional, Spain only; DECISIONS E204): `national` is the country's value in the lens's
units, which the comparative legend marks on the histogram (`web/js/ext/compare`), and `national_basis` says how it was
arrived at: `source`, the source's national row or the country's total over its total; `residents`, the mean per
resident of the municipalities with a figure, weighted as the lens weights them; `hexes`, the plain mean of the land
hexes; `hexes_land`, the people on the hexes over the land of those hexes (density: the grid's land, not the country's
published area); `hexes_covered`, the plain mean of the land hexes of the provinces the source covers (a lens with
`outside`, such as `vias_pecuarias`); `provinces_area`, the sum of the provinces with a figure over their area (the
hunting lenses, whose sheet leaves some provinces blank). `national_unit` replaces the lens's `unit` next to that figure where the unit speaks of one hex (the
wildlife lenses: "del territorio" for "del hexágono") or where Spain's figure counts something slightly different
(`apellidos_diez`: Spain's ten, not each province's). An extension may set `national_decimals` in the browser to write
that figure with other decimals than the lens's (the surnames panel, for a rare surname's ‰). Count lenses and categorical lenses have none. `check` fails a
`national` that is not a finite number, a `national_basis` that is not one of the six or sits on a lens without
`national`, and a `national_unit` that is not a string or sits on a lens without `national`.

**A reference value** (optional; DECISIONS A101): `reference` is a fixed value of the measure that is not the country's
figure, such as the 30-day legal limit of the supplier payment lens. The comparative legend draws it as a dashed tick
of its own colour with `label` beside it (`.lg-mark.reference`), on a page with `compare`; elsewhere nothing shows it,
so the lens says it in its `note` too. `check` fails a `reference` that is not `{value: finite number, label: non-empty
text}` or sits on a categorical lens.

**Categorical lenses** (`"format": "category"`): each value is an integer index into `categories` (or null);
`"categories": [{"id": "catholic", "name": "Catholic", "color": "#…", "description"?: "…"}]` (≥ 2), `ramp` = the
categories' colours in the same order, `"scale": "linear"`, `"domain": [0, n - 1]` (so the ramp stops land exactly on the
colours). The legend shows swatches (click one to show only it) and tooltips show the category name. `check` enforces all
of this.

**Spots** (optional, `"spots": true`; DECISIONS A181): a sparse lens whose few hexes would be lost at the national view
(Spain's Imserso spas). `web/js/ext/spots` rings every hex whose value is above 0 in the colour the map gives that value:
a circle at least 5 css px in radius while a hex is under 14 px, the hex's outline from there. A hex the legend's band
dims gets none.

**Named lenses** (optional keys): `names` (strings) and `labels` (per cell, the indices of the names in it, or null) make
the tooltip list what a hex holds, up to 8 (Spain's museums, castles, fiestas). A lens whose names are too many for
lenses.json says `"names_from": "<file>"` instead: the map loads `data/<file>.json` the first time such a lens opens and
builds `names`/`labels` from its `people: [{name, note?, cell}]`, in file order (names read "name (note)"); every lens
naming from the same file shares them, and the search box adds its people (by name and by `place`) once it is first
focused. A lens whose names are lines about places says `"places_from": "<file>"`: the file is `{names, labels}`,
taken as they are when the lens first opens, shared by every lens citing it, and never read by the search box
(Spain's public finance lenses, `hacienda_irpf` and `hacienda_municipios`; the crops, irrigation and livestock
lenses, `cultivos_comarcas`, `regadio_comarcas`, `ganaderia_comarcas` and `ganado_principal_comarcas`, one line per
agricultural comarca; the hospital and urgent care lenses, `hospital_destinos` and `urgencias_destinos`; the renewable capacity lens,
`centrales_renovables`; the centenarians lens, `centenarios_municipios`; the categorical groundwater lens, `acuiferos`, whose
file also feeds the Land advisor; the Imserso spas lens, `balnearios`; the two crime lenses, `crimen_lugares` and
`crimen_tipo_lugares`, DECISIONS E614). A file may give its lines as rows instead (DECISIONS A470): `{lines, vars?,
rows: [[form, ...args]], labels}`, and the map writes each row in the page's language from the template
`lines.<lines>.<form>` of `web/js/i18n/<lang>/lines.js` (`web/js/app/placeLines.js`, which lists what an argument
writes: a number in the locale with its decimals or sign, a year, a month, a municipality by its index in world.json's
`counties` or by its name, a list of places, a part of its own form); `vars` are the figures every row shares (a year, a
month), and its English layer is empty. Spain's seven municipal files are rows: `hacienda_irpf`, `hacienda_municipios`,
`hacienda_pmp`, `hacienda_deuda_anos`, `poblacion_1900_municipios`, `atencion_primaria_lineas` and `empresas_lugares`
(`pipeline/build/place_lines.py`). A lens that lists the same places per hex as another lens says
`"labels_from": "<lens id>"` and carries only its own `names`, in that lens's order; the map copies the other lens's
`labels` when it loads (`main.js`, checked by `check`). No lens of either map uses it since E614 moved `crime_type`
to its own `places_from` file; it stays for the lenses other branches may add. A lens with one line per province says `"labels_by": "state"` instead of `labels`: `names`
file also feeds the Land advisor; the Imserso spas lens, `balnearios`; the categorical radon lens, `radon`). A lens that lists the same places per hex as another lens says `"labels_from": "<lens id>"` and
carries only its own `names`, in that lens's order; the map copies the other lens's `labels` when it loads (Spain's
`crime_type` from `crime`). A lens with one line per province says `"labels_by": "state"` instead of `labels`: `names`
follows world.json's `states` and the map gives each land hex its province's line when it loads (Spain's surname
lenses and «Del olivo a la botella», `aceite_cadena`). `null_label` (optional) is what the tooltip says for a null value instead of "No data"
(Spain's main-category lens: "Nadie", nobody born there); `no_data` (optional, a list of cells) are the hexes whose null
still reads "No data" (Spain's crops lens: Ceuta and Melilla, a statistical secret, are not "Casi sin cultivos").
`hide_empty` (optional, categorical lenses) leaves out of the legend the categories no
hex has (the timeline's trades of a year).
A lens an extension builds in the browser may also carry `colorAt(i)` → `[r, g, b]`, the colour of hex `i` before
the ramp (world.js `applyLens`); none in a data file has it (the RCI lens's «Mezcla», DECISIONS A187).

**Value display** (optional keys, any lens; absent = as before): `decimals` fixes the decimals of a `pct` value
(otherwise 1 under 10 %, 0 above), a `float` value and a `years` value (otherwise 1), and `decimals: 0` writes a
`usd` or `eur` value in whole units, never abbreviated ("1049 €", not "1 mil €"); a `years` lens whose `unit` is
focused. `sited` (optional, a list of indices into `names`): the names that a resource site of the
same hex already shows on its own line; the tooltip leaves them out of the lens's list while it shows the resources
(Spain's `renewables_mw`, so a 957 MW dam is not named twice). `null_label` (optional) is what the tooltip says for a null value instead of "No data" (Spain's main-category
lens: "Nadie", nobody born there). `hide_empty` (optional, categorical lenses) leaves out of the legend the categories no
hex has (the timeline's trades of a year).

**Value display** (optional keys, any lens; absent = as before): `decimals` fixes the decimals of a `pct` value
(otherwise 1 under 10 %, 0 above), a `float` value and a `years` value (otherwise 1); `whole_from`, with `decimals`
on a `float` lens, drops the decimals from that value up ("957 MW" next to "4,5 MW"); a `years` lens whose `unit` is
longer than "years" prints its legend ticks as the number alone, the unit on its own line; `unit_in_value: true` writes the `unit` after a `pct` value in the tooltip, not on
the legend's ticks; `per` (a `usd` or `eur` lens) writes the money value per that unit in the tooltip
("315 €/m²" with `"per": "m²"`, Spain's land lenses), while the ticks keep the number alone (five "€/ha" would overprint;
the unit line says it); `bounded: true` says the domain is the value's natural range, so the legend's end ticks and band
the legend's ticks (an `int` lens's ticks also go without it); `max_decimals` writes a `float` value with the decimals
it has, up to that many ("32", "9,4", "0,29"); `unit_one` is an `int` lens's unit after exactly 1 ("1 día"); `bounded: true` says the domain is the value's natural range, so the legend's end ticks and band
hint carry no ≤/≥. `compare: false` (a lens built in the browser whose values score places, not hexes: «¿Dónde te
mudarías?») leaves out the legend's histogram of hexes and the comparative legend's lines and ticks (`ext/compare`).

**Reaching a lens's details** (optional keys, any lens; the US sets none): `also_sources`, more ids of sources.json
the legend's source line names after `source`'s (`check` validates them); `touch_details: true`, on a touch screen the
first tap on a hex shows its tooltip, as hovering does with a mouse, with "Tap again to open it" as its last line, and
a second tap on that hex does what a tap does; on a phone the legend's + also shows the description, which is
otherwise hidden there; `fly_to`, indices into `names` the categorical legend lists under its swatches, each a button
that rings the hexes `labels` gives that name and brings them into view (`app/flyToCells.js`).

**Wildlife lenses** (Spain, `pipeline/build/spain_fauna.py`): `lynx`, `bear`, `wolf`, `imperial_eagle` and
`bearded_vulture`, in group `fauna` (the first of Spain's own groups, so the picker shows it after Land), with
`"format": "pct"`, `"scale": "linear"`, `"domain": [0, 1]` (fixed, so no percentile note), `"bounded": true`,
`"decimals": 0` and `"unit_in_value": true` (the tooltip reads "43 % del hexágono en cuadrículas con la especie"), a
`scale_text` for the Almanac and `"source":
"bdn_especies"`. A value is the share of the land hex inside the EEA 10 km squares where MITECO reported the species
for 2013-2018 (84 lattice points per hex, each looked up in EPSG:3035), rounded to 0.01; 0 = no reported square there;
null = not Spanish land. The `note` (shown on desktop and phone) gives the squares' period and directive article, the
latest census figure for lynx and wolf, and that an empty square is not proof of absence. The lynx and wolf
descriptions open with their census sentence: the census total, its communities (`provinces.COMMUNITY_NAMES`), and
those the squares do not reach, each lattice point counting for the community of the SIANE municipality it falls in;
the wolf's adds the census's 2019-2024 distribution. `check(web_dir)` fails a missing lens, a value outside 0..1, a
lens without a note or with fewer than 50 hexes > 0.

Their interim files: `bdn_especies.json` = `{"period": [2013, 2018], "grid": "EEA 10 km, ETRS89-LAEA (EPSG:3035)",
"species": {"Lynx pardinus": {"directive": "art17", "code": "1362", "refgrid", "cells": [sorted "10kmE…N…"]}, …}}`;
`miteco_censos_fauna.json` = `{"censuses": {"Lynx pardinus": {"period": "2025", "figure": 2269, "unit": "individuals",
"communities": [INE community codes], "url", "page": "2"}, "Canis lupus": {…, "unit": "packs", "stable_cells": 1357,
"cells_period": "2019-2024", "sporadic_cells": 37, "page": "4-6"}}}`.

**Crops lens** (Spain, group `land`, `pipeline/build/spain_crops.py`, DECISIONS E151): `crops`, categorical
(`"domain": [0, 12]`, `"source": "ine_censo_cultivos"`, `"also_sources": ["corine"]`, `hide_empty`, `touch_details`,
a `note` saying the split is modelled, and `null_label` «Casi sin cultivos» for a hex whose crops are under 5 % of its
land, with `no_data` on the hexes of a secret comarca). Its 13 `categories` (`spain_crops.GROUPS`) carry `ha`, Spain's hectares of the group in the census, rounded (the land advisor's share bar, A48).
A value is the index of the group with the most hectares in the hex after each comarca's hectares are shared among its
hexes by CORINE points; its `places_from` file `cultivos_comarcas` has `names`, one per agricultural comarca (in code order:
«Campiña Alta (comarca agraria de Córdoba): olivar 88 %, cereales 4 %, viñedo 3 %», the census shares, or «secreto
estadístico»), and `labels[cell]` = `[the hex's comarca]` on every land hex with one. `check(web_dir)` fails a missing lens, an index out of range, a
value off land, or a split that misses the anchors (olive leads in most of Jaén's hexes; 20 or more citrus hexes in
Valencia and Castellón; a rice hex in Sevilla; forage leads in A Coruña).

**Irrigation lens** (Spain, group `land`, DECISIONS E152): `irrigable`, `"format": "pct"`, `"decimals": 0`,
`"unit_in_value": true`, percentile domain, `places_from` `regadio_comarcas`: the crops lens's `labels` and its own `names` («Mancha (comarca agraria de
Ciudad Real): 147.658 ha regables, 39 % de su SAU al aire libre; además, 86 ha de invernadero, fuera de la cifra»;
the greenhouse clause only where the comarca has «2 SAU en invernadero»). A value is the comarca's irrigable area ÷
(its «1 SAU al aire libre» − «1.5 Huertos para consumo propio») in whole percents, half up (0.19), so the name's % is
always round(value × 100); the same on every hex of the comarca; null on Ceuta and Melilla (secret) and off land.

**Crops and irrigation interim** (Spain, `pipeline/sources/es/censo_cultivos.py`, DECISIONS F60):
`ine_censo_cultivos.json` = `{"vintage": "Censo Agrario 2020 (INE)", "_files": ["51128.csv", "51131.csv"], "labels":
[INE labels in table order], "nation": {"ha": {label: ha}, "irrigable": ha}, "comarcas": {"0401": {"name": "Los
Vélez", "ha": {label: ha} | null, "irrigable": ha | null}}}`. A comarca's `ha` keeps only its non-zero labels; `null`
is a statistical secret (Ceuta and Melilla). The labels are INE's, whole («1.2 Barbechos  (incluye…)» keeps its two
spaces).
**Livestock lenses** (Spain, `pipeline/build/spain_livestock.py`, DECISIONS E230, F94), in group `land`, source
`ine_censo_agrario`, with the same `note` (census day, largest-parcel rule, why comarcas, what UGT measure) and
`touch_details`. A hex takes the agricultural comarca of its municipality, which only decides its colour; Ceuta and
Melilla, which INE hides, and a comarca with no UGT are null on both and `null_label` names them. Both carry `names` =
one per comarca in code order, "Comarca agraria de Terra Chá (Lugo): bovino 86 %" and "Comarca agraria de Terra Chá
(Lugo): bovino 86 % de las UGT" (English "Terra Chá agricultural comarca (Lugo): …"; just the place where the value is
null, and no province where it has the comarca's name), with the `labels`, in their `places_from` files
`ganaderia_comarcas` and `ganado_principal_comarcas`.

| id | format | unit | higher_is | notes |
|---|---|---|---|---|
| `livestock` | `float`, `decimals` 1, `log` | unidades ganaderas (UGT) por km² / livestock units (LU) per km² | `neutral` | the comarca's UGT (six species) ÷ its area (`comarca_km2`: the SIANE polygons of its municipalities in the map's equal-area km); `national` = all the UGT shown ÷ the area of the comarcas with figures (32.9); `check` fails a negative or non-number value, a comarca with more than one value, and a Σ comarca value × comarca area more than 0.1 % away from the census's UGT |
| `livestock_main` | `category` | species with the most LU in the comarca | `neutral` | 6 categories (`bovino`, `ovino`, `caprino`, `porcino`, `aves`, `conejas`), domain `[0, 5]`, a tie to the first; null with no UGT; `hide_empty`; `check` fails an index out of range and a hex whose category is not its comarca's |

Its interim file: `ine_censo_agrario.json` = `{"comarca_of": {INE municipality code: comarca code}, "comarcas":
{"0401": {"name": "Los Vélez", "livestock": {"bovino"|"ovino"|"caprino"|"porcino"|"aves"|"conejas"|"colmenas"|"equinos":
{"holdings": int, "heads": int, "ugt": int}}}, "5101": {"name": "Ceuta", "livestock": null}}}` (vintage "Censo Agrario
2020 (INE)"). `process()` fails if a comarca of `comarca_of` has no rows, a comarca lacks a species or is hidden only in
part, there are fewer than 300 comarcas, or the comarcas of a species and measure add up to more than 0.1 % of the "Total
Nacional" row plus 20 units away from it (and never more than one unit per comarca).
**Spain's energy lenses** (group `energy`, right after `fauna`; `pipeline/build/spain_renewables.py`, DECISIONS
E233, F95, F61–F63, A72). Wind and irradiation are the mean of the raster pixel under each of the hex's 1 km lattice points
(`spain_lattice.land_points`, the 84 points fauna uses, with their real lon/lat) that fall inside a SIANE municipality,
so sea points never count; a point takes the first window of the interim that has a value there. Every text is
bilingual; the ramps go dark to light in one hue with monotone lightness (ΔL ≥ 0.06, the dataviz validator).

| id | format | unit | scale | higher_is | notes |
|---|---|---|---|---|---|
| `wind_speed` | `float`, `decimals` 1 | m/s de media a 100 m | linear, 2–98 % domain | `good` | source `global_wind_atlas`; stored to 0.1, as shown; `null_label` (land the atlas does not model; none today); `note`: a modelled mean at hub height that does not leave out protected or built-up land |
| `solar_ghi` | `int` | kWh/m² al año en horizontal | linear, 2–98 % | `good` | source `pvgis_irradiacion`; `note`: satellite (SARAH-3) 2005–2023, not station sunshine hours (those are in the month's climate lens) |
| `renewables_mw` | `float`, `decimals` 1, `whole_from` 10 | MW renovables instalados | log | `neutral` | source `power_plants_es`; Σ MW of the plants in service with fuel `wind`, `solar`, `hydro` (no pumped storage) or `biomass`, placed with `resources.Placer` and `spain_resources.OFFSHORE_RINGS`, whole from 10 MW and to 0.1 below, halves up (`mw_value`); null (grey) on a land hex without one; `places_from` `centrales_renovables`, whose `names` = «Parque eólico Las Majas (48 MW)», «Belesar (hidráulica, 225 MW)» (`plant_name`; the fuel only when the name does not say it), `labels` = each hex's plants by MW, largest first; `sited` = the plants a map site of `resources.json` names alone (`spain_resources.plant_sites`); `partial_states` = owner indices of the provinces whose total the sources cannot give (Las Palmas, Santa Cruz de Tenerife), with `partial_label` saying why, which the energy advisor shows instead of a total; `touch_details`; `null_label` says no plant is on the list; the `note` and `partial_label` cite REE's 1173 MW for the Canary Islands; the description gives the totals by technology and REE's 2025 wind, photovoltaic and hydro figures |

`check(web_dir)` fails a missing lens or one with another group or format or no note; wind outside 1.5–15 m/s or
irradiation outside 1,000–2,400 kWh/m²; more than 10 land hexes without wind or any without irradiation; a land hex
whose `renewables_mw` is not `mw_value` of its placed renewable plants (null without one); a renewable plant off the
map; `partial_states` other than the Canary provinces; a plant whose name holds a Canary place (Hierro Hidroeolico,
Arinaga, Tenerife, Lanzarote, Fuerteventura, Gomera, Gran Canaria) placed outside them. Its NOTEs: the five windiest
and sunniest hexes with their municipality, the totals by technology, the Canary hexes with and without a value, the
pairs of the same fuel within 0.5 MW and 5 km of each other (likely duplicates to review), the points holding three
or more plants with different names (geocoder centroids), and a wind atlas file whose sha256 is not the pinned one.

Their interim files share one shape (`pipeline/sources/es/rasters.py`): `{"vintage", "level": image read (0 = full),
"step": degrees per pixel of the main read, "full_step": the file's own, "windows": [{"name", "lon0": west edge,
"lat0": north edge, "dlon", "dlat", "width", "height", "values": row-major from the north, null for nodata and
NaN}]}`. `global_wind_atlas.json` adds `"height_m": 100` and has six windows in lookup order: Ceuta and Melilla at
full resolution (0.0025°) from Spain's file and then Morocco's, then the peninsula with the Balearic Islands (lon
-9.4…4.4, lat 35.1…43.9) and the Canary Islands (lon -18.2…-13.3, lat 27.6…29.5) from the 0.01° overview, values to
0.01 m/s (about 6.5 MB). `pvgis_irradiacion.json` adds `"period": [2005, 2023], "radiation_db": "PVGIS-SARAH3"` and
has the two large windows at 0.05°, whole kWh/m² (about 0.3 MB). `power_plants_es.json` plants may now have `"fuel":
"biomass"` (powerplantmatching's Solid Biomass); `spain_resources` ignores it (not in `RANK`). `power.PPM_FIXES`
and `OSM_FIXES` correct rows by hand, each with its source (F63): the El Hierro wind farm geocoded to Granada and the
second Trillo row are dropped, Montaña de Arinaga is moved to Agüimes, El Mulato gets its name; an OSM hydro plant
tagged as pumped storage (Gorona del Viento's) has fuel `pumped_storage`; an OSM name starts with a capital.

**Spain's longevity lenses** (group `longevity`, right after `life`; `pipeline/build/spain_longevity.py`, DECISIONS
E107–E108). The census counts (`ine_censo_edad`, INE table 65034) are pooled per hex before dividing: each municipality
adds its count × the share of its census residents the hex holds. Life expectancy is the municipality's own for INE's
155, else its province's, as a population-weighted mean. The three zone measures are stored at the one decimal the map
shows (`DIGITS`: 0.173 is "17,3 %"), so a tooltip and the zones never disagree. Every text is bilingual.

| id | format | unit | higher_is | notes |
|---|---|---|---|---|
| `life_expectancy` | `years` | years at birth | `good` | `AMENITIES_RAMP`; moved here from `life` with the same values |
| `oldest_old` | `pct`, `decimals` 1 | aged 85+ among those 65+ | `neutral` | (85+ + 200 × Spain) ÷ (65+ + 200), `OLDEST_PRIOR`; 3 digits; `note`: counted where people live (care homes raise their municipality's), depopulation moves it less than the share over 65 |
| `centenarians` | `float`, `decimals` 1 | per 10,000 inhabitants | `neutral` | (c + 10,000 × Spain) ÷ (r + 10,000) × 10,000; `national` = Spain's rate; `places_from` `centenarios_municipios`: each municipality with centenarians and its whole count, with its raw rate from 10,000 residents (`RATE_MIN`); `note`: the smoothing; `touch_details` |
| `life_expectancy_65` | `years`, `decimals` 1 | more years at 65 | `good` | `name` "Vida a los 65", `heading` "Esperanza de vida a los 65"; `AMENITIES_RAMP`; `names`/`labels`: each unit (municipality or province) with both sexes, men and women; `touch_details` |
| `longevity_zones` | `category` | | `neutral` | 4 categories (none, one, two, all three), domain `[0, 3]`; `thresholds` `{oldest_old, centenarians, life_expectancy_65}` (the population-weighted 75th percentiles of the stored values); `names` = the zones ("Zona de Ourense: 67 hexágonos, 290.397 residentes", "1 hexágono" for one), `labels` = the zone of a zone hex, else null; `fly_to` = the 6 zones with most residents; `also_sources` `["ine_esperanza_vida"]`; `touch_details`; `check` fails a hex whose count is not how many of its values reach the thresholds, a hex with all three outside a zone (or the reverse), or no zone |

Icons `l-oldest-old`, `l-centenarians`, `l-life-65` and `g-longevity` (the zones lens takes it through `ALIASES`).

**Spain's public finance lenses** (group `hacienda`, right after `prosperity`; `pipeline/build/spain_hacienda.py`,
DECISIONS E136–E140, A46). Every lens is `higher_is: neutral`, spread like the income lens (the population-weighted
mean of the hex's municipalities with a figure) with a percentile domain; the `eur` ones have `decimals: 0`. Every
text is bilingual. lenses.json carries only their values: the tooltip lines are in `hacienda_irpf.json` (`irpf`,
`irpf_share`) and `hacienda_municipios.json` (the three municipal lenses), rows and labels as in a lens
(`places_from`, A470). `spain_hacienda.check` fails a file without one label per hex, a label that is not an index into
its `names` or `rows`, a file of rows without `lines` or with a row that does not open with its form, and a hex with a
value and no line (lenses.json's budget: lens files, above).

| id | format | unit | null | notes |
|---|---|---|---|---|
| `irpf` | `eur` | income tax due per return | foral provinces (`null_label`) | AEAT cuota resultante de la autoliquidación ÷ returns, tax year 2024; `places_from` `hacienda_irpf`: the 2,912 listed municipalities by code, then the province groups of municipalities of up to 1,000 inhabitants ("Zarzalejo: 4218 €/decl., 13,7 % de la renta bruta, 949 decl.") |
| `irpf_share` | `pct`, `decimals` 1 | income tax due ÷ declared gross income | as `irpf` | values at 3 decimals; `places_from` `hacienda_irpf` |
| `municipal_spending` | `eur` | non-financial spending per inhabitant | no 2024 liquidation (`null_label`) | CONPREL consolidated chapters 1–7, net recognised obligations ÷ Padrón of 1-1-2024; `places_from` `hacienda_municipios`: every municipality of the map by code ("Zarzalejo, €/hab.: gasto …, impuestos …, deuda … (1946 hab. en 2025)": the debt's residents, Padrón of 1-1-2025, next to it); `note` names «Cada 100 € del ayuntamiento» (A127) |
| `municipal_taxes` | `eur` | taxes, fees and other income per inhabitant | as `municipal_spending` | income chapters 1–3, net recognised rights, negatives as published; `places_from` `hacienda_municipios` |
| `municipal_debt` | `eur` | outstanding debt per inhabitant | never (zero is no debt) | deuda viva (Excessive Deficit Procedure) at 31-12-2025 ÷ Padrón of 1-1-2025; `places_from` `hacienda_municipios` |
| `debt_years` | `category`, `domain` [0, 5] | years of ahorro bruto to repay the debt, in six classes: `no_debt`, `under_1`, `1_5`, `5_10`, `10_plus`, `no_savings` (bands half-open, 1/5/10 years our convention) | no town hall of the hex has a CONPREL liquidation of the year (`null_label`) | `higher_is: neutral`; debt at 31-12 of CONPREL's year (`deuda_viva_cierre_conprel`) ÷ income chapters 1-5 less spending chapters 1-4 of the liquidation (`also_sources` `conprel_liquidaciones`); a hex adds the debt and savings of its municipalities with a liquidation, each split by its residents on the hexes, and takes the class of the sums; no `national` (Spain's years are in the description and in `deuda_anos.json`); `values_from` `lenses/debt_years` (A178); `places_from` `hacienda_deuda_anos`: every municipality of the map ("Valmojado: 2,3 años (deuda de 596.909 € ÷ ahorro bruto de 261.284 € en 2024)", "Abrucena: sin deuda a 31 de diciembre de 2024", "Barbate: deuda de … € y ahorro bruto negativo en 2024", "Abla: sin liquidación de 2024"; just under a band's edge, "menos de 1 año", "menos de 5 años", "menos de 10 años", so the figure never reads as the next class; a hex whose municipalities fall in different classes opens its lines with "Clase de la suma de estos municipios", the last entry of `names`); `pipeline/build/spain_deuda_anos.py`, DECISIONS E437–E440 |
| `payment_period` | `float`, `decimals` 1 | days of average payment period | no town hall of the hex reported a PMP with operations (`null_label`) | `higher_is: bad`; each town hall's PMP (RD 635/2014 art. 5) as reported for September 2026 (the 106 cesión cities) or the 3rd quarter of 2026 (the rest), source `pmp_entidades_locales`; a town hall with no payment and no pending invoice (PMP 0 by the ministry) counts as no figure; `reference` `{value: 30, label: "plazo legal"}`; `scale: log` with the fixed `domain` [1.2, 150], so the 30 days fall on the 5th of 7 ramp colours; `note` the 30 days of Ley 9/2017 art. 198.4, counted as a rule from approval (from the register entry when no approval is needed); no `national`; `places_from` `hacienda_pmp`: every municipality of the map by code ("Abla: 209,9 días", "Jerez de la Frontera: 66,0 días en septiembre", "Marratxí: no remitió su periodo medio de pago", "Campillo de Arenas: sin pagos ni facturas pendientes"); `pipeline/build/spain_pmp.py`, DECISIONS E305–E307 |
| `cada_100` | `float`, `decimals` 1, `format_value` «8,4 €» | € of every 100 the town halls of the hex spend on a slice, or take in from it | no town hall of the hex has a 2024 liquidation (`null_label`) | added by `web/js/ext/cien` after `payment_period`, values from `hacienda_cien.json` for the chosen slice (`#cien=gasto.fiestas` by default), `domain` and `national` (Spain's figure, `national_basis: source`) per slice; `note` names «Gasto del ayuntamiento» (A127); `touch_details`; DECISIONS A160, E433–E435 |

Icons `l-irpf`, `l-irpf-share`, `l-town-spending`, `l-town-taxes`, `l-town-debt`, `l-town-pay`, `l-debt-years`.
**Spain's Catastro lenses** (`pipeline/build/spain_land.py`, DECISIONS E145; source `catastro_municipios`, F90). A
ratio is pooled per hex before dividing: each municipality adds its numerator and its denominator × p ÷ its population
(the share of its residents the hex holds). The age is not averaged: the hex takes the municipality with most residents
in it that has a single ponencia. Null on the foral hexes (Álava, Gipuzkoa, Bizkaia, Navarra), with `null_label`; the
build fails on any other null land hex the lens does not explain. `icon` is null: the quick row shows the emoji.
Descriptions name the edition and the 31 December reference date.

| id | group | format | unit | scale | notes |
|---|---|---|---|---|---|
| `land_value` | `prosperity` | `eur` | cadastral value of urban land, €/m² | `log` | Σ V_SUELO ÷ Σ SUPERF_URB; home's ramp; `note`: a tax value dated by the ponencia |
| `ponencia_age` | `prosperity` | `years`, `decimals` 0 | years since the last cadastral valuation | `linear` | AREF − ULT_REVISION («año de la última valoración», the year the values took effect; DetalleCampos.pdf) of the largest-p municipality; null also on the two merged Galician municipalities |
| `rural_value` | `land` | `eur` | cadastral value of rustic land, €/ha | `log` | Σ rustic value ÷ Σ rustic ha; a value of 0 is null |
**Spain's Imserso spas lens** (`balnearios`, group `life`, last of it; `pipeline/build/spain_balnearios.py`, DECISIONS
E469-E472; source `imserso_termalismo`, F172, with `siane`). A count lens: `values` are the spas of the Imserso Thermal
Programme 2027 on each land hex (0 where none, null at sea), `format: "int"`, `domain` [0, 4] fixed (`domain_top`:
the largest count, 3 today, rounded up to a multiple of 4 so the legend's five ticks are whole numbers; the percentile
would give [0, 0]), a five-stop `ramp`, one per count, `higher_is: "neutral"`, `touch_details`, `icon: "l-balneario"`, emoji ♨️,
`heading`, `unit`/`unit_one` and a `note` that says it is not every spa in Spain. Its lines come from
`places_from: "balnearios"`; the values are small enough gzipped to stay in lenses.json (A179).

| id | format | unit | scale | notes |
|---|---|---|---|---|
| `balnearios` | `int` | spas in the programme | `linear` | each spa at its municipality's capital (SIANE `centre`, `spain_named.shore_cell`); the annex's numbered lodgings of one spa count once (87 rows → 76 spas) |

**Spain's coastal watchtowers lens** (`torres`, group `heritage`; `pipeline/build/spain_torres.py`, DECISIONS A232,
E532, E533; source `wikidata_torres`, F216, F217, with `siane` and `natural_earth_es`). `format: "category"`, four
categories (`ninguna`, `1 torre`, `2 torres`, `3 o más`) with their `ramp`, `domain` [0, 3], `spots`,
`higher_is: "neutral"`, `touch_details`, `icon: "l-torre"`, emoji 🗼, `heading`, `unit`/`unit_one`, `null_label`,
`note` and `description` (the rules, the source, the query's date and the gaps). `values`: the watchtowers 5 km or less
from the coast on each land hex near the coast (the interim's `near_cells`), capped at 3; null at sea and inland, where
`null_label` says the lens leaves inland towers out. `names`: one line per tower on the map («Torre del Gerro (BIC, a
0,3 km del mar)», «… (BIC, en la orilla)» under 0,05 km; the English overlay has «(BIC heritage, 0.3 km from the
sea)»), then one per corsair raid («Saqueo de Cullera, 1550» / «Sack of Cullera, 1550»); `labels`: per hex the indices
of its raids and then its towers, null at sea. A raid is in `labels` only, never in `values`.

| id | format | unit | scale | notes |
|---|---|---|---|---|
| `torres` | `category` | watchtowers | `linear` | each tower at its point nearest the sea, on that hex or the land hex beside it (`shore_cell`); a coastal tower without a land hex (Formentera, Cádiz) is counted in the interim's figures and left off the map |

**Spain's tourists per resident lens** (`turistas`, group `life`, right after `tourist_homes`;
`pipeline/build/spain_turistas.py`, DECISIONS E689, E691; source `ine_turismo_moviles`, F293, with `ine_padron`).
`values`: the tourist trips of 2025 (residents of Spain from another province plus foreign visitors, both by municipality
of main destination) per Padrón resident, on each hex the twelve months of `turistas.json` over its residents (the
population-weighted mean of its municipalities, the rule of `tourist_homes`), two decimals; null where a hex has no
residents. `national`: INE's national totals of the year ÷ Spain's Padrón (`national_basis: "source"`). `units`:
municipality (each municipality's trips of the year ÷ its residents), so expeditions rank municipalities. `format:
"float"`, `decimals: 1`, `scale: "log"` (percentile domain), `higher_is: "neutral"`, icon `l-tourist-homes`, emoji 🧭, a
`description` and `note` that say a trip is not a person and that trips inside one province are not counted. The browser
adds `turistas_mes` after it (`web/js/ext/turistas`, turistas.json).

| id | format | unit | scale | notes |
|---|---|---|---|---|
| `turistas` | `float` | tourist trips a year per resident | `log` | a hidden cell (under 30) counts 0; the lens equals Σ12 of turistas.json ÷ its residents (`check` fails beyond 0.006) |

**Spain's land classification lenses** (group `land`; `pipeline/build/spain_zoning.py`, DECISIONS E275–E276; source
`siu_clases_suelo`, F114). The SIU polygons are shared among the hexes by area (`geo.polygon_cells`, A94, step
0.25 km); a hex's share is Σ km² of the class ÷ Σ km² classified, and it has one only when the SIU classifies at least
half of its land (classified km² ÷ `lenses.land_km2`); otherwise null with `null_label` «Sin dato: el SIU clasifica
menos de la mitad de su tierra…». The map and `plan_age` can describe different plans (the polygons are the plan the SIU
digitised, the age is the instrument in force in `plan_mun`): the three descriptions state in how many mapped
municipalities they differ (`spain_zoning.plan_mismatch`). The
build fails when a null land hex has 6 or more of its 7 samples in municipalities with a map, and when the hexes'
Spain shares drift more than 0.2 points from the published row. `icon` is null: the quick row shows the emoji.

| id | format | unit | scale | notes |
|---|---|---|---|---|
| `suelo_urbano` | `pct` | of classified land | `linear` | urbano consolidado + no consolidado; the `developed` ramp; `national` 0.023 from `clases_suelo_nac` (`source`); `note`: what the plan classifies, not what is built |
| `suelo_urbanizable` | `pct` | of classified land | `linear` | urbanizable delimitado + no delimitado; `national` 0.019 (`source`) |
| `plan_age` | `years`, `decimals` 0 | years since the plan in force was approved | `linear` | the plan list's year (from its sheet name) − FECHAFIGURA of the municipality with most residents in the hex among those with a plan (`spain_land.largest_part`); every municipality has one, with a SIU map or without; FECHAFIGURA can be the date of a texto refundido; `null_label` «Sin planeamiento general» |
**Spain's election lenses** (group `government`, last of Spain's groups; `pipeline/build/spain_elecciones.py`,
DECISIONS E121–E123). One Congreso election at a time: `lenses.json` holds the **latest** election's values and the
selector (`web/js/ext/elecciones`) swaps them. Each municipality's votes, census and voters are spread over its hexes
with the Padrón weights of `spread_population`, after the municipalities that changed since the election are joined to
today's (`ine_alteraciones`). The election of July 2023 goes by census section inside each municipality (E594): the
Ministry's polling stations (`infoelectoral_mesas`) summed by INE section (`ine_secciones`, 1 January 2023), each
section's census and votes shared among the municipality's hexes it covers by area (`geo.polygon_cells`, 0.25 km
step), and what no section places (a section without a polygon, or on none of the municipality's hexes) spread by
population; a municipality whose sections do not add up to the municipal file goes wholly by population. All four have
`source: "infoelectoral"`, `also_sources: ["ine_alteraciones", "infoelectoral_mesas", "ine_secciones"]`,
`touch_details`, `election_date` (the ISO date of the election the values are of), `null_label` (the Ministry's file
has no data for the hex's municipalities) and a `heading` "… · generales de julio de 2023".

| id | format | unit | higher_is | notes |
|---|---|---|---|---|
| `elecciones` | `category` | list with most votes | `neutral` | argmax of the lists' summed votes, lists counted with their national head (file 03); `categories` = every party of `pipeline/sources/es/data/partidos.csv` that leads some hex in some election, in the CSV's order, then `empate` (an exact tie, grey); `hide_empty`; `note`: the colours are a convention (Wikipedia's party colour table) |
| `participacion` | `pct`, `decimals` 1 | voters ÷ census, residents in Spain | `neutral` | Σ (list + blank + null votes) ÷ Σ census at the count, CER only; `national` = Spain's CER turnout (0.7041 in 2023); `note`: the latest election's `note` of `elecciones.json` (with CERA, 66.6 %); fixed `domain` (2nd–98th percentile of every election's hexes pooled) and `scale_text` |
| `fragmentacion` | `float`, `decimals` 1 | effective parties | `neutral` | Laakso–Taagepera 1 ÷ Σ pᵢ² over the lists' votes; `national` from the summed municipal rows (CER), like the hexes; fixed `domain` and `scale_text` like `participacion` |
| `voto` | `pct`, `decimals` 1 | share of the valid vote | `neutral` | the share of lists + blank that one option took in the hex (E590-E592): `option` = its key, the latest election's most voted list (PP in 2023); `ramp` and `domain` its style in `elecciones.json` `voto.styles`; `national` = Spain's share (municipal rows, CER); `note`: the blocs are this map's classification; the panel swaps option, election, ramp, domain, heading and `national` |

Icons `l-ballot`, `l-turnout`, `l-fragment`, `l-vote-share` and `g-government`.

**`elecciones.json`** (Spain, same builder; loaded by `web/js/ext/elecciones` the first time one of the three lenses
opens): `{"vintage": "2023-07-23", "tooltip_lists": 3, "parties": [{id, name, color, description}] (= the categories
of `elecciones`, same order; `name` the siglas as the Ministry writes them, `description` the full name of the latest
list of it that leads a hex, or the names of the different candidacies with those siglas that lead hexes in one
election),
"domains": {"participacion": [lo, hi], "fragmentacion": [lo, hi]}, "elections": [{"id": "2023-07", "date": "2023-07-23",
"kind": "congreso", "official": true (the file's own S/N flag), "file": "02202307_MUNI.zip", "last_modified" (the
server's, the update date the licence asks to give), "lists": [{siglas, name (without stray quotes or a trailing
hyphen), party: index into parties | null, head: list index (a list that counts with another, PSC with PSOE)}] (the
national heads, most voted nationally first, then the other lists with municipal votes), "national": {census_cer,
voters_cer, turnout_cer, fragmentation (Σ of the municipal rows), census, voters, turnout (file 07's national row, with
CERA), cera_consistent (the CERA that row implies has a census and a turnout of 0–100 %; false in 1977, 1979, 1982),
top: [{list, votes, share (of lists + blank)}] (file 08, the 5 with most votes)}, "note" (the participacion lens's note
for that election), "coverage": {municipalities, units, merged: [{into, name, codes, names}], left_out: [{code, name,
census}], no_result: [{code, name}], mismatch: {municipalities, votes} (file 06 against file 05), over_census: [{code,
name, census, voters, cells}] (rows with more voters than census, kept as the file has them, and the hexes their unit
reaches)} (names: today's INE name when the code exists, else the file's in title case)}]}`, oldest first; the last is
the lenses' election and also has "top", its tooltip lists packed as in `elecciones_votos.json`. Each election also has
"base": {kind: "municipios"} or, for July 2023, {kind: "secciones", file (the MESA ZIP), municipalities, sections,
votes (placed by section), left (spread by population), municipal (those municipalities' votes), off (municipalities
whose sections do not add up)}, and "options": [{key, kind: "list" | "bloc" | "other", list (a list option's head),
bloc (a bloc's id), share (of Spain's valid vote, CER, 4 dp)}]: the heads with 1 % of Spain's valid vote or 10 % of a
province's, most voted first (heads of one party row joined), each bloc with votes (`pipeline/sources/es/data/
bloques.csv`: one row per party of partidos.csv, `izquierda`, `derecha`, `centro`, `territorial` or `ninguno`), then
`otros`, every other head. The top-level "voto": {folder: "elecciones_cuotas", styles: {key: {color, ramp (5 stops from
#1d1a2f to the colour and a tint of it), domain ([0, 98th percentile of every election's hexes for that key])}}, rule
(the URL of bloques.csv), blocs: [{id, name, description}], others (the name of `otros`)}.

**`elecciones_cuotas/<id>.json`** (Spain, same builder, numbers only: no language overlay; fetched with
`app.loadNumbers("elecciones_cuotas/<id>")` when the vote lens shows that election): `{"shares": [[‰ | null per land
cell] per option of that election, in its order]}`, a hex's share of the valid vote in thousandths, null exactly where
the election has no result. About 250 kB each (65 kB gzipped), 16 files.

**`elecciones_votos.json`** (Spain, same builder; loaded when another election than the latest is picked or play
starts): `{"vintage", "elections": [{"id", "winner": [category index | null], "turnout": [0–1+, 3 dp | null],
"fragmentation": [2 dp | null], "top": [list, share ‰, list, share ‰, list, share ‰ per cell; -1, -1 where there are
fewer]}]}`, every election but the latest, in the order of `elecciones.json`. Both files store land cells only: the
cells with an owner in `world.json`, in index order. Both files' `.en.json` overlays carry the tie's English name and nothing else. `check`
fails when the lenses are not of the latest election, the votes file lacks an election, a per-cell array has another
length or a value off the land, a value is out of range, two categories leading hexes in one election have colours
closer than ΔE 10 (CIE76), or 15 within three hexes, an election leaves more than 0.5 % of its census off the map, a hex
is over 100 % turnout and no row with more voters than census reaches it, or an official file's national row does not
reconcile with its municipal rows (`cera_consistent`; a NOTE for the files flagged not official, 1977–1996); it lists
what each election leaves out in a NOTE.
**Spain's wellbeing lenses** (group `government`, the last of Spain's groups; `pipeline/build/spain_wellbeing.py`,
DECISIONS E226). Each hex carries its autonomous community's verdict (owner → province → `COMMUNITY_OF`): how the
share of residents aged 16 and over who answer 7 to 10 out of 10 in INE's Living Conditions Survey compares with the
rest of Spain. Both lenses: `format` `category`, `categories` `below`, `same`, `above` (values 0, 1, 2; `ramp` their
colours, `domain` [0, 2]), `scale` `linear`, `higher_is` `neutral`, `source` `ine_ecv_bienestar`, `touch_details`,
`note` (the rule: above or below only beyond the combined margin; no ranking inside a category), `null_label`
"Muestra demasiado pequeña"; null off Spanish land and for a community whose 95% margin is over `MAX_MARGIN` (0.06:
Ceuta and Melilla). `names` = the 19 communities in `COMMUNITIES` order ("Navarra: 80,0 % ± 4,0 · 1619 personas en 790
hogares · por encima de España (71,6 %) · 2021–2025: 78,6 · …", or for an uncoloured one "Ceuta: 68,5 % ± 12,7 (473
personas): muestra demasiado pequeña para colorear"); `labels` = [the community's index] on every Spanish land hex,
Ceuta's and Melilla's included; `survey` = `{year, latest_published, communities: {code: {share, margin, compare}}}`
(`compare`: `above`, `below` or `same`), what `check` reads.

| id | variable | INE table | Spain 2025 |
|---|---|---|---|
| `life_satisfaction` | PW010, life satisfaction | 74726 | 71.6% |
| `social_trust` | PW191, trust in most people | 74606 | 50.0% |

A community is `above` or `below` when its microdata share differs from the rest of Spain's (`rest`) by more than
`Z` × √(se_c² + se_rest²) (`Z` = 1.96), else `same`. `check(web_dir)` fails a missing lens or `survey` block, a hex whose
value is not its community's verdict (or not null where the community is not coloured) and a coloured community with
a margin over `MAX_MARGIN`; a NOTE when lenses.json is missing and when `latest_published` is newer than `year`.

**Spain's surname lenses** (group `people`; `pipeline/build/spain_apellidos.py`, DECISIONS A98, A111, E287-E289,
E321). Each hex carries its province's figure from INE's 50 most frequent first surnames of the province's residents
(`ine_apellidos`, 1 January 2025); null off Spanish land. All three: `source` `ine_apellidos`, `icon` `l-surname`, `higher_is` `neutral`,
`touch_details`, the same `note` (first surname only, residents, INE's capitals without accents, province figures).
`apellido_frecuente` carries `labels_by: "state"`: `names` has one line per province, in the order of
world.json's `states`, and the map gives each hex its province's line (`main.js`, next to `labels_from`; no per-hex
`labels` in the file). All three carry `values_by: "state"` in the same way: `values` has one figure per province, in
the order of `states`, which `main.js` spreads over the hexes through `owner` when lenses.json loads; the pipeline's
`check` does the same (`cell_values`). The build computes the hexes' values and their percentile domain first and
writes them per province last (`compact_by_state` in `pipeline/build/lenses.py`, called by `spain.py`; it fails on a
province whose hexes differ). That keeps 52 numbers per lens in the first download instead of one per grid cell
(A111). `apellidos_diez` and `apellido` have no tooltip lines. The panel `web/js/ext/apellidos` opens with any of them.

| id | format | unit | notes |
|---|---|---|---|
| `apellido_frecuente` | `category` | the province's most frequent first surname | one category per surname that leads a province (`id` its lower case, `name` as INE writes it), by provinces led then name, GARCIA first in the quietest colour; `hide_empty`; `names` = «Teruel: GARCIA 18,4 ‰, PEREZ 18,0 ‰, MARTINEZ 14,7 ‰ · el más característico, ALQUEZAR (2,6 ‰, 107 veces su peso en España)»; `distinctive` = the most characteristic surname of each line of `names` (the daily game's clue 5) |
| `apellidos_diez` | `pct`, `decimals` 1, `unit_in_value` | of residents with one of the province's ten most frequent first surnames | Σ of the ten's ‰ ÷ 1000; `national` = the same over Spain's ten (`spain.top10_share`, 0.1727), `national_basis` `source`, and a `national_unit` that says it is Spain's ten, not each province's (E288); percentile domain |
| `apellido` | `float`, `decimals` 1, `log` | ‰ of residents | the ‰ of `surname` (GARCIA in the file) where it is among the province's 50, else null (`null_label` «Fuera de sus 50 más frecuentes»); fixed `domain` [1.4, 92] and `scale_text`; `national` = Spain's ‰ of `surname` (first-surname count ÷ residents); `heading` = «GARCIA, primer apellido»; the panel replaces `values`, `heading`, `national` (to 3 significant figures) and `surname`, and sets `national_decimals`, the decimals the comparative legend writes Spain's figure with (2 significant figures: a surname of 24 people is 0,00049 ‰) |

`check(web_dir)` fails a missing lens, a hex whose value is not its province's, categories that are not the provinces'
leaders, `distinctive` and `names` not one per province, a lens whose values are not written per province
(`values_by`), a province without 50 rows in descending order or with a ‰ outside the fixed domain, provinces whose residents do not add up to Spain's (±0.01 %), an `apellidos_diez` national
figure that is not Spain's ten, and an `apellidos_espana.json` under 86,000 rows or not starting with GARCIA; a NOTE
without the files.

**Spain's first-name lenses** (group `people`; `pipeline/build/spain_nombres.py`, DECISIONS A248, E548, E549). Both
categorical, `icon` `l-surname`, `higher_is` `neutral`, `touch_details`, `hide_empty`, `values_by: "state"` (one value
per province, as the surname lenses), no tooltip lines in the file: `web/js/ext/nombres` writes the tooltip (`lens.tip`)
once its files are in. The file holds each lens's default view; the panel swaps `values`, `categories`, `ramp`,
`domain` and `heading` for the others and puts them back on close. While the game «¿De qué década?» is open it also
swaps `description` and `null_label` and blanks the lens on screen (every value null), so the map gives no clue.
`nombre_decada`'s `heading` is the default view's `heading` from `nombres_decadas.json`, the one the panel shows.

| id | source | default view | notes |
|---|---|---|---|
| `nombre_bebes` | `ine_nombres_nacidos` | the latest year, boys | each province takes its community's most given name (INE publishes newborns' names by community only). Categories: one per name that ever leads two or more communities in one year, the same for every year of a sex (the most leading name first; no name takes a grey), then «Empate en cabeza» and «Encabeza solo aquí» (a name that in no year leads two communities at once); `null_label` «El fichero del INE no trae este dato» for a list INE's file gets wrong |
| `nombre_decada` | `ine_nombres_decada` | 2010-2019, men | the most frequent name of the people resident on 1 January 2025 born in the province in the period; categories per view (names leading two or more provinces, each in its babies' lens colour when it has one and otherwise the palette's next free colour, then tie and «Encabeza solo aquí», a name leading only that province in the period) |

`check(web_dir)` fails a missing lens, a hex whose value is not its unit's in the default view, values not written per
province, years with a gap, a view without its 19 communities or 52 provinces, more coloured names than the palette
(14), a name index outside its table, and fewer than 15 game candidates for any of the 22 periods and sexes; a NOTE
without the files.

Its interim file, `ine_ecv_bienestar.json`:

```
{"year": 2025, "latest_published": 2025,
 "design_effect": {"year": 2024, "deff": 1.4379,
   "variables": {"HY020": {"mean": 36995.73, "se_ine": 240.05, "se_households": 200.186, "deff": 1.4379},
                 "PY010G": {"mean": 23779.67, "se_ine": 195.806, "se_households": 165.996, "deff": 1.3914}}},
 "measures": {"life_satisfaction": {"variable": "PW010", "table": 74726,
   "nation": {"share": 0.716, "micro_share": 0.71652, "n": 59076, "households": 29205, "se_households": 0.00328,
              "se": 0.00394, "series": {"2021": 0.714, …, "2025": 0.716}},
   "communities": {"01": {"share": 0.686, "micro_share": 0.68537, "n": 6630, "households": 3184,
                          "se_households": 0.00859, "se": 0.0103, "margin": 0.02018,
                          "rest": {"micro_share": 0.72314, "se": 0.00425}, "series": {…}}, …}},  // 19 codes
  "social_trust": {…, "variable": "PW191", "table": 74606}}}
```

`share` and `series` are INE's table (one decimal, as a fraction); `micro_share`, `n`, `households` and
`se_households` come from the microdata (`ecv_bienestar.estimate`, households as clusters); `se` is `se_households` ×
√`deff` and `margin` is `Z` × `se`; `rest` is the same estimate for every other community together. `design_effect`
compares INE's standard errors of two national income means with the full design (Eurostat's Annex 3 of the Spanish
EU-SILC quality report, its sheet "Cross sectional data_Country") with ours from the microdata of that year
(`design_effect`, `calibration`); `deff` is the larger. `series` runs from 2021.
**Spain's coverage lenses** (group `life`, right after `commuters`, so after the browser's `rail_madrid` too;
`pipeline/build/spain_health.py`, DECISIONS E235, E236, E168). Minutes by car from each municipality's SIANE capital to the
nearest destination, the fastest CartoCiudad route among the K nearest in a straight line (the next K when none is
reachable, up to 9; a route shorter than 0.98 × its straight line less 500 m stopped short and counts as not found); a hex is the population-weighted mean of its municipalities in whole minutes, null where none has
a route. Both lenses: `format` `duration`, `scale` `linear`, `higher_is` `bad`, `ramp` = `spain_transit.RAMP`, `unit`
"minutos en coche", `touch_details`, `hour_ticks` (short legend ticks from an hour on: "1,5 h" on the half hour, "1 h
23" off it, never rounded), a fixed `domain` (`[0, 120]` and `[0, 20]`, so the ticks fall on round values), `heading`,
`null_label`; `places_from` `hospital_destinos` and `urgencias_destinos`, whose `names` = the destinations some
municipality has nearest, "Hospital Santa Bárbara · Soria", and `labels[cell]` = `[k]`, the one most of the hex's
residents have nearest, or null;
`thresholds` = `{"minutes": [a, b], "share": [s_a, s_b], "people": [n_a, n_b], "residents": n}` (residents beyond each
cut ÷ residents with a time, counted by municipality: `share` = `people` ÷ `residents` at 4 decimals); `stats` =
`{"placed": {method: count}, "origins", "k", "kth" (municipalities whose best was the K-th candidate), "no_route":
[municipality names], "toponym": [municipalities routed from their toponym], "median_kmh"}`, for `check` (the
hospital lens adds `via_complex`; urgent care adds `dropped`, `all_day`, `nursing`, `on_call`). `note` gives the shares
and the OSRM comparison (`osrm_contraste`, F69).

| id | source | thresholds | notes |
|---|---|---|---|
| `hospital` | `cnh_hospitales`; `also_sources` `["cartociudad_salud", "osm_hospitales", "osrm_contraste"]` | 30 and 60 min | public general hospitals (CNH class C11, public body or RUP/substitute concierto, plus `PUBLIC_EXCEPTIONS`, less prison hospitals), K = 4 |
| `urgent_care` | `sanidad_urgencias`; `also_sources` `["cnh_hospitales", "cartociudad_salud", "osrm_contraste"]` | 15 and 30 min | min(the municipality's hospital time, its best of the K = 3 nearest CatDUE points but GS); names add " · 24 h" when the catalogue's hours are "24 horas." and nothing more |

`check` fails a missing lens, a value outside 0..300, a label outside `names`, an `urgent_care` hex above its
`hospital` hex, or a `share` that is not `people` ÷ `residents`; for the country's own web data, with the interims at
hand, also a route shorter than its straight line that a lens reads as found, a route faster than 130 km/h along it
less 60 s, and a destination more than 1 km outside its municipality; WARN two hospitals of different complexes at one
position outside the capital. NOTEs: placement counts (`osm`, `osm_named`, `address`, `street`, `locality`,
`capital`), the routes that stopped short, the share of municipalities whose best was the K-th candidate (WARN above
5 %), the municipalities without a route and those routed from their toponym, the median implied speed, the CNH
hospitals that took their complex's concierto, the urgent care points left out (locality not found), and the general
hospitals outside the public network in a municipality more than 15 min from a public one. Icons `l-hospital` and `l-urgent-care`.

Their interims: `cnh_hospitales.json` = `{"year": 2025, "via_complex": 114, "hospitals": [{"code", "ccn", "name",
"address", "postcode", "municipality" (INE, 5 digits), "municipality_name", "class" ("C11"…), "dependency" (1–8 public,
20 private, 21 mutual insurer, 22 NGO), "agreement" (the concierto, a complex's resolved; null when the structure
sheet lacks the hospital), "complex", "beds"}]}`; `sanidad_urgencias.json` = `{"year": 2026, "points": [{"id", "kind"
(acronym: PAC, SUAP, GS…), "service", "centre", "address" (in-word expansions undone, F97), "postcode", "locality",
"municipality", "hours", "all_day", "nursing", "on_call"}]}`;
A hospital placed by `osm_named` (E168) carries the municipality of its OSM position in `municipality` and the
catalogue's in `cnh_municipality`. `osm_hospitales.json` = `{"hospitals": [{"id": "way/…", "names": [...], "lonlat"}]}` (named only);
`cartociudad_salud.json` = `{"geocoded": {"find|<query>" | "candidates|<query>" | "find_id|<id>|<type>": answer},
"routes": [[o_lon, o_lat, d_lon, d_lat, metres | null, seconds | null]]}`, an answer being `{type, muniCode, lat, lng,
id, poblacion}` or null (a list of them for `candidates`), a null `metres` a pair the router found no road for. Its raw files are
`geocoder.jsonl` (`{"k", "a", "err"?}` per request) and `routes/<province of the origin>.jsonl` (`{"o", "d", "found",
"m", "s"}` per pair). `osrm_contraste.json` = `{"routes": [{"o", "d", "cc": [metres, seconds] (CartoCiudad's), "m",
"s" (OSRM's; absent when OSRM found none), "example"?}]}`, from `osrm.jsonl`, one line per route.

**Spain's primary care lens** (group `life`, right after `urgent_care`; `pipeline/build/spain_atencion_primaria.py`,
DECISIONS A373-A375, E683-E685, F291): `atencion_primaria`, «El médico que viene», `heading` «Centro de salud,
consultorio o ninguno». `format` `category`, three `categories` (`centro_salud` #1f6f78, `consultorio` #d9a441,
`ninguno` #9a4a3c), `ramp` their colours, `scale` `linear`, `domain` `[0, 2]`, `higher_is` `neutral`, `source`
`sanidad_atencion_primaria`, `also_sources` `["ine_padron", "siane"]`, `null_label` (a map municipality the catalogue
neither lists nor can give centres), `touch_details`, `icon` `l-primary-care`, emoji 🩺, `places_from`
`atencion_primaria_lineas`, `note` (game voice, one rounded figure per sentence), `description` (the exact figures).
A hex's value is the category with most of its residents (the Padrón weights; a tie to the lower index; null when no
municipality has one). `stats` = `{municipalities: {centro_salud, consultorio, ninguno, sin_dato}, residents: {same
keys}, padron_year, centres: {cs, consultorio}, zones: {one_cs, several_cs, no_cs, adscribed}, dependency: {one,
several, zone_without_cs, no_km, paired, named}, readings: {paired, named} (the zone or centre name of the most
populous example | null), km: {median, p90, max} | null, largest_none: [[name, residents]] (5), largest_consultorio:
[name, residents] | null, corrected: [[centre, the catalogue's municipality, ours]]}`; `dependency` counts the
consultorio-only municipalities by how many municipalities with a centro de salud their zones have (`no_km`: those whose
SIANE capital is their centro de salud's, left out of `km`; `paired`, `named`: the lines with a reading of a name),
`zones` the zones with some centre by their centros de salud.
`atencion_primaria_lineas.json` = `{lines: "ap", vars: {year}, rows: [one row per map municipality, by INE code],
labels: [per hex, the indices of its municipalities' lines, most residents first | null]}` (A470). `atencion_primaria.json` (loaded by
`web/js/ext/medico` the first time the lens is on with a hovered hex; not in `lenses.json`) = `{xy: [[x, y]] (the SIANE
capital in map km, 1 decimal), kind: [0 | 1 | 2 | null], to: [[k…] | null]}`, aligned with `rows`; `to` lists, for a
consultorio-only municipality whose zones have centros de salud, the lines of those municipalities with a distance,
nearest first (null when none has one).
`check` fails arrays out of line, a municipality without a line, kinds that are not the stats' (or, for the country's
own map, the interim's), a `to` that does not run from a consultorio to centros de salud, and a hex whose value is not
the category of one of its municipalities; WARN a straight line over 60 km and a correction of `CORRECTIONS` that no
longer applies; NOTEs the five most populous municipalities
with no centre and a stale edition. Its interim: `sanidad_atencion_primaria.json` = `{"year": 2026, "updated":
"05-02-2026", "centres": [{"id", "zone", "type" ("1" centro de salud, "2" consultorio), "name", "locality",
"municipality", "management"}], "zones": {id: {"name", "target" (the zone an attached zone counts as, else its own
id)}}, "municipalities": {INE code: name}}`.

**Spain's waiting-list lenses** (group `life`, right after `urgent_care`; `pipeline/build/spain_listas_espera.py`,
DECISIONS E290–E295, F120–F122): `surgery_wait` and `specialist_wait`, the mean days already waited by the patients on
the structural surgical waiting list and on the list for a first specialist consultation on the latest SISLE-SNS cut.
`format` `int`, `unit` «días» / "days", `unit_one` «día» / "day", `higher_is` `bad`, `ramp` `spain_transit.RAMP`,
`domain` `[0, 180]` (fixed), `source` `sisle_listas_espera`, `heading` the name and the cut's date, `note`,
`description`, `national` the SNS row's days with `national_basis` `source`. `values` = per hex, its community's days
(hex → province → community; Ceuta and Melilla their own), null off land. `places_from` names a side file,
`listas_espera_cirugia.json` / `listas_espera_consultas.json`, `{"names": [19 Text lines in INE order], "labels":
[[k] | null per hex]}`; a line gives the days, the rate per 1,000 people with a tarjeta sanitaria as published, the
share over six months or 60 days (latest cut only), the patients, the longest specialty among those with at least 100
patients and the December series of days. `sisle` = `{"cut", "latest_published", "nation": days, "communities":
{code: days}}` for `check`, which fails a missing lens, block or side file, a `values` array not one per hex, a hex
whose value is not its community's days, a `national` that is not the SNS row (and, for the country's own web data, a block that differs from the
interim), and NOTEs a newer cut linked from the ministry's landing page. Icons `l-surgery-wait` and
`l-specialist-wait`.

Its interim, `sisle_listas_espera.json`, from `pipeline/sources/es/data/sisle_listas_espera.csv` (written by
`pipeline/sources/es/tools/sisle_pdf.py`; columns `cut,list,community,specialty,patients,rate,days,share`, `community`
an INE code or `SNS`, `specialty` `TOTAL` or the ministry's label, empty = null, the PDFs' SHA256 in `# file=… sha256=…`
header lines): `{"cuts": ["2019-12-31", …], "latest", "latest_published" (the newest cut the landing page links),
"rectified": {"date", "community", "list" (the list it touched, `surgery`), "note_url"}, "files": {name: {"url", "last_modified", "sha256"}}, "lists":
{"surgery" | "consult": {"nation": {cut: {"patients"? (surgery only), "rate", "days", "share"}}, "communities": {code:
{"series": {cut: {"rate", "days"}}, "latest": {"patients", "rate", "days", "share", "specialties": [{"name",
"patients", "days"}]}}}}}}`. `share` is a fraction; `rate` per 1,000 as published; the consultations' `patients` come
from the TOTAL column of the specialty table. `process` fails when a cached PDF's SHA256 is not the CSV's.

**Spain's nursery school lens** (group `knowledge`, right after `bachelors`; `pipeline/build/spain_escuela_infantil.py`,
DECISIONS E568–E570, F234–F235): `escuela_infantil`, the net enrolment rate of children aged 0 to 2 in the latest school
year, by autonomous community, as a share. `format` `pct`, `unit` «niños de 0 a 2 años en escuela infantil» / "children
aged 0–2 in nursery school", `higher_is` `neutral`, `ramp` its own (`RAMP`), `domain` `[0.2, 0.7]` (fixed, a convention; values beyond take the end colour), `decimals` 1, `source`
`educabase_escolarizacion`, `heading` the name and the school year («curso 2025-26 (avance)»), `touch_details`, `note`,
`description`, `national` the TOTAL row as a share (three decimals) with `national_basis` `source`, `units` at the
`community` level. `values` = one per province (`values_by: "state"`), its community's share (Ceuta and Melilla their
own). `places_from` names `escuela_infantil.json`, `{"names": [19 Text lines in INE order], "labels": [[k] | null per
hex]}`; a line gives the rates under one, at one and at two, and the 0-2 rate ten school years earlier (the latest 0-2 rate
is the lens value, not repeated).
`escolarizacion` = `{"year": "2025-26", "avance": bool, "nation": %, "communities": {code: %}}`, the rates as published,
for `check`, which fails a missing lens, block or side file, a side file without 19 lines, a hex whose value is not its
community's share, a `national` that is not the TOTAL row (and, for the country's own web data, a block that differs
from the interim).

**Spain's empty homes lenses** (group `life`, right after `homeownership`; `pipeline/build/spain_casas.py`, DECISIONS
E692-E694, A382): `casas_vacias` (INE's empty dwellings ÷ all) and `casas_semanas` (very low plus sporadic use ÷ all),
from `ine_viviendas_consumo`. `format` `pct`, `decimals` 1, `higher_is` `neutral`, own `ramp`, percentile `domain`,
`heading` «… · censo 2021 (luz de 2020)», `touch_details`, `note`, `description`, `national` INE's Spain row (four decimals, basis
`source`), `units` at the `municipality` level (the listed municipalities only). `values` per hex: the
population-weighted mean of its municipalities' shares (listed, the province's pooled rest, or the municipality a
post-census one split from). Both have `places_from: "casas"`: `casas.json` = `{"names": [Text], "labels": [[k] | null
per hex]}`, one line per listed municipality or pooled rest («Abla: 21 % vacías, 23 % de poco uso»), the hex's units
from the most populous. INE's «Mediana consumo anual» stays in the interim and is not shown: the table does not say
which dwellings it covers. `check` fails a missing lens or file, a value outside [0, 1],
a `national` that is not the interim's, a label count that is not the hex count and a label outside the names.

Its interim, `educabase_escolarizacion.json` (vintage «curso 2025-26 (avance)»): `{"latest": "2025-26", "avance": bool,
"years": ["1991-92", …], "ages": {"0_2" | "lt1" | "1" | "2": {"nation": {year: % | null}, "communities": {code: {year:
% | null}}}}, "notes": {"1" | "2" | "3" | "*": the PX notes word for word}, "tables": {age: {"table": "escolar_05",
"csv", "px"}}}`. Rates are percentages as published, one decimal, AMBOS SEXOS only; `null` is the Ministry's `..`.
A `0.0` is kept as published, but in the older years it often marks a year a community did not report (Galicia's 0-2
rate is 0.0 until 2001-02, Navarra's until 1999-00), not zero enrolment: no reader may show those years as data, and
the lens's build fails on a 0.0 in a year it shows. `process` fails on the checks of F235.

**`personajes.json`** (Spain, `pipeline/build/spain_personajes.py`; the `names_from` file of `great_people` and
`great_people_kind`, and the timeline's people): `{"vintage", "categories": [{id, name, color}] (the categorical lens's),
"timeline": {"until": 2026, "max_life": 122, "approximate": 113, "longer": 31, "left_out": {"no_birth", "no_death",
"inconsistent"}}, "people": [{"name", "note": "pintor, 1881–1973", "place": "Málaga", "cell", "kind": index into
categories, "qid", "life": [1881, 1973], "approx": true}]}`, most famous first. `life` = the years in which the person may have been alive, both
included, as integer astronomical years (0 = 1 BC, -669 = 670 BC); absent for someone who cannot be placed in time
(counted in `timeline.left_out` by reason). A birth or death given only as a decade or a century counts in full
(`approx: true` on the person; `approximate` counts them, `longer` counts the lives that then span more than
`max_life` years); someone Wikidata does not record as dead (no date-of-death statement of any kind), born in
`until - max_life` or later, is alive up to `until`, the year of the Wikidata download (DECISIONS E105). A death
recorded without a usable date leaves the person out (`no_death`) and prints as "1915–?" in the note. `personajes.en.json` carries only the English notes and
places: the numbers stay in the Spanish file. Its `check(web_dir)` fails a person off Spanish land, a lens whose counts
or main categories differ from the file, a `timeline` of the wrong shape (`until`, `max_life`, `approximate`, `longer` whole numbers, `left_out` one whole
number per reason), a `life` that is not two integers in order up to `until`, and `timeline` counts that do not
match the people; NOTEs count those shown alive today past 100 and the lives longer than `max_life`.

**`habitantes.json`** (Spain, `pipeline/build/spain_habitantes.py`, written by `spain.py`; loaded by the comparative
legend the first time someone picks "por habitante"; DECISIONS E205): `{"vintage": "INE Padrón, 1 de enero de 2025",
"source": "ine_padron", "people": [int|null per cell]}`, the residents of each land hex as `spread_population` shares
the Padrón among the hexes (the population lens's own), rounded; 0 on a land hex no municipality reaches, null off
Spanish land. About 130 kB, 15 kB gzipped. `check` fails a list of the wrong length, a value that is not a whole number
of 0 or more, a land cell that is null, a cell off land that has residents, or a total more than 0.5 % off nation.json's
Padrón population.

**`partida.json`** + `partida.en.json` (Spain, `pipeline/build/spain_partida.py`; loaded by «Tres ciudades», the game
dock's third tab, the first time it opens; DECISIONS A130, A131, A349, E374-E376, E381, E659, E660): about 530 kB,
210 kB gzipped (the trades add 120 kB, 47 kB gzipped). `{"version": 1, "id": "<6 base-36 chars>", "sources": [7 INE
source ids], "vintage": {"padron", "census", "rd", "gdp", "oficios"},
"years": [2016…2025], "census_year": 2024, "rd_year": 2025, "yields": {"food",
"production", "science", "culture": [int per land hex]}, "modelled": {the same keys: [int]}, "pop": {"2016"…"2024":
[int]}, "spain_pop": {"2016"…"2025": int}, "gdp_pc": {"<province fips>": {"2016"…: int}}, "gdp_stage": {"<year>":
Text}, "oficios": {"tec", "art", "campo", "serv", "otros", "modelled": [int per land hex]}, "oficios_year": 2024,
"notes": {"estimado", "science", "census", "gold", "oficios": Text}}`. Every array is in land rows (A467); the `id`
still hashes those hexes as `cells`, so it did not change when the list left the file. Yields follow nation.json's definitions (Food
A, Production B + C + F, Culture R, employed residents of the 2024 census; Science (J + M) × the community's R&D
personnel per J + M worker), shared among each municipality's hexes like every municipal lens and rounded by the
largest remainder: Food, Production and Culture add up exactly to nation.json, Science to the communities' sum
(310,151 against INE's national 310,336); Ceuta's and Melilla's hexes have `science: null`. `modelled` is the part of
each yield that comes from municipalities under 500 residents, whose sections INE does not publish (E375). `pop` is
the Padrón of 1 January of each year on the same shares, with merged and split municipalities filled (E376); 2025 is
`habitantes.json`'s and is not repeated. `gdp_pc` is each province's GDP ÷ its Padrón residents of the same year, in
euros, for every year of the ten INE publishes for it: 2016-2024 everywhere, and 2025 for the nine single-province
communities and cities its advance estimate covers. `gdp_stage` is INE's estimate stage of each year it gives one
for (avance, provisional, definitivo). `oficios` are the employed residents of the 2024 census (`ine_censo_ocupaciones`)
by CNO-11 major group, folded into five trades: `tec` 2 + 3, `art` 7 + 8, `campo` 6, `serv` 5, `otros` 1 + 4 + 9;
«No consta» is in none. They are shared among the hexes like the yields and rounded by the largest remainder, so each
trade adds up exactly to Spain's figure in table 69959; `modelled` is the part of each hex's five trades together that
comes from municipalities under 500 residents (E375's method, E660). `id` hashes everything the game's model reads (this file's arrays, the
trades included, `habitantes.people`, the heritage, museums, castles and fiestas lens values, the wonders' cells and rules, the grid
and its owners, `world.json`'s `water` and `rivers` for the Entorno, nation.json's yields), so a game code made on
other data is recognised (A131, A204). `check` fails arrays of the
wrong length, totals that do not add up exactly, a year's residents more than `spain_habitantes.TOLERANCE` off the
Padrón, a 2025 row, `modelled` above its yield, an empty `gdp_pc`, a trade array of the wrong length or with a value
that is not a whole number ≥ 0, a trade that does not add up to Spain's (when the interim is there), trades'
`modelled` above their total, and an `id` that is not its inputs'. The US has no
such file and no tab.

**`partida_1900.json`** + `partida_1900.en.json` (Spain, `pipeline/build/spain_poblacion_1900.py`; loaded by «Tres
ciudades» when «Jugar en 1900» is first pressed; DECISIONS A352, A353, E662-E664): about 320 kB, 138 kB gzipped.
`{"version": 1, "id": "<6 base-36 chars>", "scenario": "1900", "sources": ["ine_poblacion_censos", "ine_alteraciones",
"ine_padron"], "vintage": {"censos", "padron"}, "years": [1900, 1910, …, 1981, 1991], "census_dates": {"<year>":
"<ISO date>"}, "pop": {"<year>": [int per land hex]}, "spain_pop": {"<year>":
int}, "placed": {"<year>": int}, "left_out": {"<year>": [{code, name, pop}]}, "hecho_used": {"<year>": [codes]}, "notes":
{"derecho", "units", "off", "spain": Text}}`. `pop` is each census's units (E662) spread over their hexes with the Padrón
weights and rounded by the largest remainder to `placed`, the residents of the units with hexes; `spain_pop` is the sum
of INE's province pages (Ceuta's and Melilla's own figures), which is the published census total but for the
differences in `PAGE_DIFFERENCES` (E664), listed in `notes.spain`; `left_out` lists the codes with no municipality of today
or no hex. `id` hashes `years`, the land hexes as `cells` (A467), `pop`, `spain_pop` and the grid with its owners
(A131). `check` fails a row list that is not one per land hex, other years or scenario, a row that does not add up to `placed`, placed and left out
above Spain's total, an `id` that is not its inputs', a file over 600 kB, a `spain_pop` that differs from the published total other than by `PAGE_DIFFERENCES`, the lens `poblacion_1900` anywhere but right
after `density`, its `national` other than the Padrón ÷ Spain's 1900 total and, with the interims, a province whose
municipal figures do not add up exactly to INE's total. The US has no such file.

**`partida_mejor.json`** + an empty `partida_mejor.en.json` (Spain, `pipeline/build/spain_partida_mejor.py`, which runs
`web/js/ext/game/mejor.js` in node; loaded with partida.json by «Tres ciudades»; DECISIONS A208, A209, E508-E510): about
3 kB. `{"version": 1, "id": "<partida.json's id>", "rules": "<partida.js VERSION, P4>", "best": {"01"…"17":
{"code": "P4-<id>-d<day>-…", "total": int}, "free": {"code": "P4-<id>-l-…", "total": int}}}`. One key per community of
`partida.js` REGIONS (the 17 autonomous communities; Ceuta and Melilla have one land hex each) and `free` for all of
Spain. A community's `code` is a daily game code (A131) of the first day that draws it (`regionDay`), so its borders
stay inside it (A446, E725); `free`'s is a free game code. Each first turn opens with three foundations on land of that
community (any land for `free`) and the other moves are border picks; `total` is `score().total` of that code played again on this data: the best game the search found, not
the best possible one (E508). `check` fails an `id` that is not partida.json's, `rules` that are not partida.js's
VERSION, missing or extra keys, a code out of A131's grammar or of other rules, id or mode, a first turn that is not
three foundations, a founding hex off land or outside its community, and a `total` that is not a whole number above
zero; that every code replays to its `total` is tests/test_partida_mejor_js.py's. Rebuilding Spain needs node. The US
has no such file.

**`recetario.json`** + `recetario.en.json` (Spain, `pipeline/build/spain_recetario.py`; loaded by «Tres ciudades» the
first time the tab opens, only when the page lists it; DECISIONS A220-A223, A296, E520-E523): about 130 kB, 30 kB gzipped.
`{"version": 2, "sources": ["wikidata_recetas", "gastronomia_es", "calidad_diferenciada", "ine_censo_cultivos",
"ine_censo_agrario"], "vintage": {"wikidata", "census": Text}, "thresholds": {"density": 3, "ha": 100, "holdings": 10},
"products": [{"id", "name": Text, "emoji", "kind": "crop"|"livestock"|"coast", "census": [census lines or species] |
null}], "masks": [int per land hex], "recipes": [{"qid",
"name", "kind": "dish"|"sweet"|"cheese"|"sausage"|"bread"|"drink"|"other"|"registered", "products": [product ids],
"ingredients": [{"qid", "name", "products": [ids]}], "zone": int|null, "provinces": [INE province codes]}],
"outside": [{"qid", "name", "reason": "unassigned"|"no_label"}], "notes": {"rules", "pantry", "coast", "wikidata":
Text}}`. Bit k of a mask is `products[k]` (23 bits): the products the hex's agricultural comarca stands out in (per
hectare of SAU, at least `density` times Spain's amount, the sum of the comarcas; a crop from `ha` hectares, a species
from `holdings` holdings; the closest one when none reaches it) and the sea for a land hex next to ocean or coast
water, and nothing else. A recipe's `products` are what it needs; an ingredient with no products is pantry. A recipe
that is a protected name has `zone`, an index into the food lens's `names`, and is made by a hex with that label
instead. Names are Wikidata's labels, each language falling back to the other. `check` fails a mask list that is not
one per land hex (A467), a bit beyond the products, a sea bit on any hex but the
coast's or missing from one of them, a recipe with neither products nor zone, an unknown product and a zone in no cell
of the food lens; a missing file is a NOTE. The US has no such file.

**`rangos.json`** + `rangos.en.json` (Spain, `pipeline/build/spain_rangos.py`; loaded by «Tres ciudades» the first time
the tab opens, only when the page lists it; DECISIONS A346-A348, E656-E658, F282): about 4 kB.
`{"version": 1, "source": "boe_lrbrl", "law": {"id": "BOE-A-1985-5392", "article": "26.1", "url":
"https://www.boe.es/buscar/act.php?id=BOE-A-1985-5392#a26", "consolidated": the BOE id of the consolidated text read
(today "BOE-A-2016-6839"), "wording": {"id": "BOE-A-2013-13756", "law": "Ley 27/2013", "in_force": "2013-12-31"}, the
law 26.1's words come from}, "vintage": Text, "ranks": [{"id": "aldea"|"villa"|"ciudad"|"urbe", "name": Text, "over":
int, "paragraph": "a".."d", "law_text": the paragraph verbatim (Spanish in both files), "services": [{"legal": the law's
phrase, "name": Text}]}], "notes": {"rule", "titles": Text}}`. A territory is of rank k when its residents are more than
`ranks[k].over` (0, then the law's cuts); each rank's services are those its paragraph adds. `check` fails when there
are not four ranks in a–d order, `over` is not 0 and then strictly ascending whole numbers, a rank has no services, a
`legal` phrase is not in its `law_text`, or the English overlay is missing; that the overlay holds only texts is
`tests/test_i18n.py`'s check of every data file. A missing file is a NOTE. The US has no such file.

**`fiestas.json`** (Spain, `pipeline/build/spain_fiesta.py`; read by the fiesta calendar, `web/js/ext/fiestas`, when it first
opens, and by «España ahora», `web/js/ext/ahora`): `{"vintage", "days_years": [2026, 2027, 2028],
"fiestas": [{"name", "category": "internacional|nacional|autonomica", "declaration": "Festa de Interese Turístico de
Galicia" | null, "community", "place": "O Carballiño" | null, "municipalities": [INE codes], "cells": [hex indices],
"when": "Agosto: segundo domingo" | null, "months": [1..12], "days": [["2026-11-30", "2026-12-08"], …]}]}`, every fiesta of the `fiestas` lens in the order of its
`names` (so a `labels` index is a fiesta here); one with no municipality in its source (declared for a whole community, held in a different village each year) has none and no cells. `name`, `place`,
`declaration`, `community` and `when` are written as the official source writes them, in its language; `when` is the
source's text (a rule such as "el 12 de septiembre de cada año", or one year's edition such as "13 de febrero de 2026 -
18 de febrero de 2026"), null where the source gives no date; `months` are the months that text names, empty for a
movable feast it does not tie to a month (Semana Santa, Carnaval). The State's lists give no dates: an Internacional or
Nacional fiesta has those of its community's entries for the same fiesta (`state_same`), their distinct texts joined by
"; " and the union of their months, and none without such an entry. `days` are the inclusive ranges that text pins in
the years of `days_years` (the latest ISO date of `vintage` and the next two), each in the year it starts, merged where
they touch, in order; empty when the text pins no exact day (a month, a season, a weekend rule, Corpus Christi:
`pipeline/build/fiesta_days.py`, DECISIONS F220). They restate the source's text, never add to it.

**`embalses.json`** (Spain, `pipeline/build/spain_embalses.py`; read by the reservoirs lens, `web/js/ext/embalses`, when
it first opens): `{"vintage": "2026-11-24", "provisional": true, "dates": ["1988-01-05", …], "basins": [{"name": "Segura",
"cells": [hex indices], "actual": [hm³ | null per date], "capacity": [hm³ | null per date]}], "reservoirs": [{"name",
"boletin_name", "basin": index into basins, "use": "hidroelectrico" | "consuntivo", "lon", "lat", "x", "y" (map km), "cell", "placed":
"boletin" | "wikidata" | null, "qids"?: [Wikidata ids], "first", "last" (indices into dates, or null), "capacity" (last
reported hm³), "actual" (hm³ in its last reporting week)}]}`. `dates` are every Boletín Hidrológico Tuesday, ascending,
a week apart (E91). A basin's `actual` and `capacity` are the sums over the reservoirs that report that week, null in a
week with none; basins are in the Boletín's order (`Embalses_Mapa` `ambito_id`). An unplaced reservoir (E91) has null
`lon`, `lat`, `x`, `y`, `cell` and `placed`. `boletin_name` is the name as the Boletín writes it ("Conchas, Las",
"Vellón,El-(Pedrezuela)"), the key of every match; `name` is that name tidied to read ("Las Conchas", "El Vellón
(Pedrezuela)"). Spain's figure is not stored: the browser sums the basins.

**`embalses_semanas.json`** (Spain, same builder; loaded the first time the week leaves the latest one or a reservoir
is clicked): `{"vintage", "changes": [[hm³ | null per date] per reservoir], "capacity": [[[date index, hm³], …] per
reservoir]}`, the reservoirs in the order of `embalses.json`; a capacity entry starts a run that lasts until the next.
`changes` holds each reservoir's water as its first report, then each report less the one before it, null where it
did not report (`spain_embalses.changes`; `series.js weekRows` turns it back into one row per week): 0.31 MB with
gzip, against 0.71 MB for the week-by-week matrix.
Both files' `.en.json` overlays are `{}`. `check(web_dir)` fails when a basin series is not the sum of the matrix, the
Boletín map's week differs from its total by more than 0.5 hm³ or lies more than a week from the last date (a week
off is a NOTE, compared when the dates hold it), a placed point lies more than 2 km outside its basin, the dates are
not Tuesdays a week apart, or a reservoir's `first`/`last` disagree with its values.

**`novedades.json`** (Spain, `pipeline/build/spain_novedades.py`; loaded by `web/js/ext/novedades` after the first frame,
for the button's dot): what changed in the latest release of ten sources against the release before it that the
publisher compares it with (DECISIONS E200), newest data first. The `title` carries one figure and its comparison,
without the dates `period` gives, rounded from five significant digits on; the exact figures are in the first line
(DECISIONS E372).

```jsonc
{"items": [{
  "id": "embalses-2026-11-24", "kind": "embalses", "source": "boletin_hidrologico",   // a sources.json id
  "date": "2026-11-24", "previous_date": "2026-11-17",   // the end of the period the data describe, and of the one compared
  "period": Text, "title": Text,
  "lines": [{"text": Text, "places"?: [proper names it speaks of], "cells"?: [hex], "states"?: [world.json state index]}],
  "cells"?: [hex], "states"?: [state index],             // the headline's place
  "lens"?: "home",                                        // a lenses.json id coloured on click
  "open"?: {"lens": "embalses", "semana": "2026-11-24"}, // hash params of a lens with its own panel
  "tag"?: "provisional" | "experimental",
  "values": {"now": 58.55, "before": 57.0, "unit": "pct|pp|count|eur_m2|ha|eur|t|days", …}
}]}
```

`kind` is one of `embalses`, `viviendas_turisticas`, `valor_tasado`, `padron`, `incendios`, `banda_ancha`,
`aeropuertos`, `puertos`, `pib`, `listas_espera`, `aguas_bano`, `escasez`, `nombres`, at most one item each; a source without its previous period has none. `id` is
`<kind>-<period>` (`valor_tasado-2026T2`, `padron-2025`, `listas_espera-2025-12`, `aguas_bano-2025`, `nombres-2025`).
`nombres` gives each sex's most given name of INE's latest year against the year before and the name that rose the
most among the first ten (with its sex), or a line saying the ten keep last year's order; a first name's line lights
the communities it leads alone or tied. Its `open` is `{"lens": "nombre_bebes", "nombres": "<year>-m"}`, the view its
title opens too, and `values` holds the two
first names' counts (`unit` `babies`). `date` is a week's Tuesday, the last day of a month or quarter,
1 January for the Padrón or 31 December for a year; there is no build date, so a rebuild from the cache writes the same
bytes. The `.en.json` overlay holds the English `period`, `title` and `lines[].text`. `values` holds the headline's
numbers unrounded for check() and the tests (the reservoirs add `now_hm3` and `before_hm3`, the Padrón `lost` and
`compared`, the fires `mean`, the GDP INE's `stage` and `previous_stage`, "Avance", "Provisional" or "Definitivo");
the browser does not print them. The source title and download date on each card come
from `sources.json`. `check(web_dir)` is a NOTE without the file and fails on a `source` missing from `sources.json`, a
duplicate id, items not newest first, a `date` that is not ISO, a hex off the land of `world.json` or a state index
outside its states, a `lens` missing from `lenses.json` (or, for a lens an extension adds, `aguas_bano`, without its
data file), an `open.lens` without its data file (`<lens>.json`, or the file of `EXTENSION_LENSES`: `aguas.json` for
`aguas_bano`, `nombres_bebes.json` for `nombre_bebes`), and when the reservoirs'
hm³ are not the Σ of the basins in the last two weeks of `embalses.json`, the Padrón's Spain is not `nation.json`'s
population, the airports' total is not the Σ of `infrastructure.json`'s passengers, or the waiting list's Spain and
cut are not those of its lens (`national`, `sisle.cut`) in `lenses.json`; it NOTEs the kinds with no item.
**Spain's labour lenses** (group `prosperity`, after `home`; `pipeline/build/spain_trabajo.py`, DECISIONS E141–E144).
The monthly two carry the latest month; their `domain` is fixed over every month (the 2nd–98th percentile of all the
months' hex values) and written into the description, `period` is that month ("2026-10"), `national` Spain's rate
then and `heading` the name with the month ("Paro registrado · octubre de 2026"), which the legend and the tooltip
show; the description speaks of «the month in the title», so the panel changes `values`, `heading`, `national` and
`period` together. A hex pools its municipalities before dividing (counts and residents aged 15–64 × the share of each one's
residents it holds), and a municipality without a rate is left out of both sums.

| id | format | unit | higher_is | notes |
|---|---|---|---|---|
| `registered_unemployment` | `float`, `decimals` 1 | registered unemployed per 100 residents aged 15–64 | `bad` | SEPE; icon `unemployment`; `null_label`: under 5, not published; `national`, `period` |
| `affiliates` | `float`, `decimals` 0 | Social Security affiliations per 100 residents aged 15–64 | `good` | a `>=N` total counts N; employees where the employer's account is, so it passes 100; `null_label`: under 5, or not listed; the description gives the latest NACIONAL row against the municipalities' sum; `national`, `period` |
| `wage_share` | `float`, `decimals` 1 | % of residents' gross income | `neutral` | ADRH 30825: Σ wages ÷ Σ gross income of the hex's municipalities (Padrón × gross income per person × share); `also_sources` `["ine_adrh"]`; `null_label`: INE publishes no figure (small, or statistical confidentiality) |
| `wage` | `eur` | mean annual wage per wage earner, € | `good` | AEAT by province of residence, each municipality its province's; `null_label`: the foral territories |
| `empresas_saldo` | `signed_pct`, `decimals` 1 | change in active businesses since 1 January of the first comparable year (2023) | `neutral` | INE DIRCE (`ine_dirce_municipios`), right after the labour lenses; units with a numeric total in both years and 100 businesses or more in the first carry their own change, the rest of each province is the province's total less them (secret municipalities included); a hex is the residents-weighted mean of its municipalities' rates; symmetric `domain` [−m, m] (m the 98th percentile of \|rate\| on land, `spain_migration.shared_domain`), `ramp` BrBG 7 (E211); `national` Spain's row; `note` (always shown): counted at the head office, a net change; `touch_details`; `units` for the own units of one municipality; `values_from` `lenses/empresas_saldo`; `places_from` `empresas_lugares`: one line per unit, up to three per hex, the most residents first ("Madrid: 297.693 empresas activas a 1 de enero de 2025, 15.601 más que en 2023 (+5,5 %). Industria −25; construcción +2066; comercio, transporte y hostelería +2096; resto de servicios +11.464."; a secret group "industria: secreto estadístico"; no groups "El INE no da sectores por debajo de 1.000 habitantes."; a rest's group that an own unit without sectors leaves unknown "…: sin cifra, porque un municipio con cifra propia no tiene sectores", and no group known in one sentence; "Resto de la provincia de Teruel (224 municipios sin cifra propia): …"); the description computes the median absolute change over the window of the municipalities with 4 to 19 businesses in the first year (`median_change`); `pipeline/build/spain_empresas.py`, DECISIONS E698–E700 |

**`trabajo.json`** (Spain, written by `spain.py` from `spain_trabajo.lenses`; loaded by `web/js/ext/trabajo` the first
time its panel opens): `{"vintage": {lens: text}, "months": ["2006-01", …, "2026-10"] (every month, no gap), "years":
[2006, …], "denominator_break": "2021-01" (the
Padrón's residents aged 15–64 before, the census's from then), "suppressed_from": the first month with SEPE's «<5»,
"lower_bound_from": the first with a Social Security «>=N», "domain": {lens: [lo, hi]}, "series": {lens: {"nation":
[count per month], "provinces": {INE code: [count per month]}, "national": [rate per month]}}, "residents":
{"nation": {"YYYY": residents aged 15–64}, "provinces": {INE code: {"YYYY": …}}} (each year's denominator, a year
after the last published taking the last), "published": {"affiliates": [the Social Security's NACIONAL row per month,
with the affiliations of no municipality], "registered_unemployment": {"YYYY-MM": SEPE's total for Spain, in the
months of `sepe_paro.PUBLISHED`}}, "uncovered": {lens: {map municipality: [first, last month]} it had no figure,
hidden ones aside}}`. Counts are the sums of the source's municipalities, so from `suppressed_from` Spain's paro
misses at most 4 per hidden municipality, and the affiliations miss those of no municipality, which the panel gives
beside them from `published`.

**`trabajo_YYYY.json`** (one per year, loaded the first time a month of that year is shown): `{"months": ["YYYY-01",
…], "registered_unemployment": [[rate × 10 as an integer | null per land hex] per month], "affiliates": [[rate | null
per land hex] per month]}` (land rows, A467). All `.en.json` overlays are `{}` but `trabajo.en.json`'s vintages. `check(web_dir)` fails when a
year file is missing or not months × land hexes, the months of the year files are not `trabajo.json`'s, a monthly lens is
not the last month (values, `domain`, `period`), SEPE's municipal sum is not its published total in a month before
`suppressed_from`, the Social Security's is above its NACIONAL row in some month, or `national` is not the counts ÷
`residents`; a NOTE lists the `uncovered` municipalities with their months.
**`aire.json`** (Spain, `pipeline/build/spain_aire.py`; read by the air lenses, `web/js/ext/aire`, the first time one
opens): `{"version": 1, "year": 2025, "baseline": 2019, "vintage": Text, "sources": ["miteco_calidad_aire"], "rules":
{"hex", "nearest", "who", "eu", "o3", "method": Text}, "lenses": {"aire_no2" | "aire_pm25" | "aire_o3": {"note": Text}},
"nearest_km": 40, "baseline_capture": 75, "stations": [{"eoi": "ES1672A", "name", "municipality", "province": INE
code, "kind": "trafico" | "fondo" | "industrial", "area": "urbana" | "suburbana" | "rural", "rural": "remota" |
"regional" | "cercana" | null, "x", "y" (map km), "cell", "no2": {"v" (µg/m³), "capture" (% of the year), "method":
"fija" | "indicativa" | "aleatoria", "v2019": µg/m³ | null} | null, "pm25": {same} | null, "o3": {"days", "legal",
"legal_years": [years], "capture", "method"} | null}], "reference": {"who": {"no2": 10, "pm25": 5}, "eu": {"no2": 40,
"pm25": 25, "o3_days": 25}, "eu2030": {"no2": 20, "pm25": 10}}}`. A station is in the file when it has a 2025 value
of at least one pollutant; `x, y` is its own position and `cell` the hex it counts in (E181). `v2019` is set only when
the station had at least `baseline_capture` % of data in 2019. Ozone's `days` are the days of the year with a maximum
daily 8-hour mean above 120 µg/m³; `legal` is the legal 3-year mean of those days over `legal_years`, null when no
year was valid (E184). `name` and `municipality` are as MITECO writes them. The overlay `aire.en.json` holds the English
`vintage`, `rules` and notes. `check(web_dir)` fails when a station lies off Spanish land, outside its province or more
than 15 km from its hex's centre, a value is out of range (NO₂ 0-200, PM2.5 0-100, ozone 0-366), or there are fewer
stations than the source's minimums; a province without an NO₂ station is a warning.

**`chimeneas.json`** (Spain, `pipeline/build/spain_chimeneas.py`; read by the chimney lenses, `web/js/ext/chimeneas`,
the first time one opens; 1.4 MB, 290 kB gzipped): `{"version": 1, "year": 2024, "vintage": Text, "sources":
["miteco_prtr"], "rules": {"what", "scope", "air", "since2017", "position", "hex", "privacy", "method": Text}, "lenses":
{"chimeneas_<p>": {"note": Text}}, "pollutants": {"co2" | "nox" | "sox" | "pm10" | "nh3" | "ch4": {"name": Text,
"short": "CO₂", "domain": [t, t], "total_t", "facilities"}}, "sectors": {"1"…"9": Text}, "unplaced": [{"code", "name" |
null, "sector", "activity", "municipality", "province", "why": "match" | "municipality" | "province" | "inset", "r"}],
"facilities":
[{"code": "1529", "name": Text as registered | null, "sector": "1"…"9", "activity": "1.a.i", "municipality",
"province": INE code, "x", "y" (map km), "cell", "repaired": true (only when set), "r": {"co2": [tonnes, "M" | "C" |
"E"], …}}]}`. `r` holds only the
pollutants the complex declared to air, in tonnes with 4 significant figures, and the method letter (measured,
calculated, estimated). Facilities are ordered by code; `x, y` is PRTR-España's published point, kept only within 5 km
of the complex's SIANE municipality, and `cell` the hex it counts in (the climate stations' rule, E302); `repaired`
marks a point whose longitude only fits its municipality with the sign changed, and is drawn so. `name` is null in sector 7 (E300); the parent company is never in the
file. `domain` is each lens's log scale (E296). `total_t` and `facilities` count every complex with that pollutant,
placed or not; `why` says why one is unplaced: the source found no single marker (`match`), the published point is more
than 5 km from the complex's municipality or SIANE has no municipality of that name in its province (`municipality`),
it has no land hex of its province near it (`province`) or it is under the Canary inset box (`inset`). The overlay `chimeneas.en.json` holds the English
`vintage`, `rules`, notes, pollutant and sector names. `check(web_dir)` fails when a complex lies off Spanish land,
outside its province or more than 15 km from its hex's centre, more than 5 km from its municipality (with the interims
at hand, on the country's own web data), an amount is not above zero or has no method letter, a
sector 7 complex has a name, a pollutant's complexes do not add up to its total (0.05 %), or there are fewer complexes
than the source's minimum; the share of hexes outside each lens's domain is a note, a warning above 5 %.

**`aguas.json`** (Spain, `pipeline/build/spain_aguas.py`; read by the bathing-water lens, `web/js/ext/aguas`, the first
time it opens, and by «¿A cuánto la playa?», `web/js/ext/playa`, with `playa.json`; 752 kB, 77 kB gzipped, budget 120
kB in `check`; DECISIONS A172, E457-E460): `{"version": 1, "season": 2025, "vintage": Text, "sources":
["sanidad_aguas_bano"], "classes": ["excelente", "buena", "suficiente", "insuficiente", "sin_clasificar"], "points":
{"code": [PM EUROSTAT], "name": [the report's name without its PM tag and without the municipality it ends with, a trailing «(El)» put first, capitalised (E457); Text «, punto N» when two of a municipality would read the same], "municipality": [index into places],
"kind": [0 sea | 1 inland], "x": [map km], "y": [map km], "cell": [hex], "class": [0-4], "class_2024": [0-4 | null],
"samples": [2025 samples | 0], "first": ["2025-06-01" | null], "last": ["2025-09-15" | null]}, "places": ["Adra
(Almería)"], "unplaced": [{"code", "name", "municipality", "kind", "class", "why": "coords" | "inset" | "municipality" |
"province"}], "near": {"point": [per hex: index into points | null], "km": [int | null]}, "near_excellent_sea":
{"point", "km"}, "totals": {"2025": {"sea": {class: n}, "inland": {class: n}}, "2024": {…}, "evolution": {"years":
[2015…2025], "<class>": [n per year]}}, "rules": {"thresholds": {"sea" | "inland": {"excelente" | "buena" |
"suficiente": {"ie": UFC/100 ml, "ec": UFC/100 ml, "p": 95 | 90}}}, "text": Text, "position": Text, "links": [{"label": Text, "url"}], "muni_km": 5.0, "station_km": 15.0}, "description":
Text, "note": Text}`. The points are columns in code order; `class` is the Ministry's (A172), `class_2024` the 2024
report's joined by municipality and point name (E460). `x, y` is the published position, kept only within 5 km of the
municipality of the point's code (E458); `near` is null off the land and on a side of the Canary inset with no point.
Its interim, `sanidad_aguas_bano.json`, comes from `pipeline/sources/es/data/aguas_bano.csv` and
`aguas_bano_totales.csv` (written by `pipeline/sources/es/tools/aguas_bano_pdf.py`; columns
`year,community,kind,code,municipality,point,class` and `year,scope,community,class,count`, headers with each PDF's
SHA256) and the two samples workbooks: `{"vintage", "season", "points": {code: {"name", "municipality_name", "zone",
"province", "community", "kind": "M" | "C", "municipality": INE code, "lon", "lat", "coords_from": 2025 | 2024 | null,
"n_samples", "first", "last", "class_2025", "class_2024"}}, "totals": [rows], "join_2024": {"rows", "matched"},
"latest_published", "files": {name: {"url", "last_modified", "sha256"}}}`; `files` has the workbooks and reports, not
the landing page, which is fetched every time and keeps only its newest data year (`latest_published`). The class names and colours of the lens live in `web/js/ext/aguas/model.js` and `web/js/i18n/*/aguas.js`. The overlay
`aguas.en.json` holds the English `vintage`, `rules.text`, `rules.position`, `rules.links[].label`, the names with
«point N», `description` and `note`. The description names the municipalities none of whose points has a land hex of
its province within `station_km` (Formentera); `muni_km` and `station_km` are the builder's `MUNI_KM` and `STATION_KM`,
which the panel's reasons for a point off the map quote. `check(web_dir)`
fails when the points and the unplaced ones do not add up, class by class, to the 2025 sea and inland totals (the
season's column of Tablas 44 and 42), Tabla 40's total is not their sum for 2025 or 2024, (with the interims at hand)
the communities of Tablas 37 and 38 do not add up to them (Tabla 39 is checked only by the PDF tool), more than 1 % are unplaced, a point is off land or more than 15 km from its hex's centre,
(with the interims at hand) a point is more than 5 km from its municipality or on a hex of another province, the 2024
join matches under 97 % of the 2024 report's rows, a `near` or `near_excellent_sea` km is more than 1 km off the
brute-force nearest on 50 hexes, or the file is over its gzip budget; it WARNs when the Ministry's page lists a newer
data year.

**`format_value`** (optional, a lens built in the browser): a function that writes a value with its own units, used
for the tooltip, the legend ticks and the panel key instead of `format` (the chimney lenses' "218 kg", "16,3 t", "2,52
Mt", "100 g", "< 1 g"); the Almanac writes the scale's ends with it too. No US lens sets it.

**`hides_layers`** (optional, a lens built in the browser): the ids of the static layers that hide while the lens is open
(`["rail"]` for the train lens and `["roads"]` for the two road traffic lenses, which draw their own network). No US
lens sets it.

**`transit.json`** (Spain, `pipeline/build/spain_transit.py`; loaded by `web/js/ext/transit` the first time the lens
`rail_madrid` opens; 744 kB, 86 kB gzipped, on the timetable of 9 December 2026):

```jsonc
{"version": 1, "vintage": "Horarios de Renfe, Ouigo e Iryo del miércoles 9 de diciembre de 2026",
 "sources": ["horarios_tren", "osm_ferrocarril", "siane"],
 "date": "2026-12-09", "week": ["2026-12-07", "2026-12-13"],   // the day (DECISIONS E101) and its Monday to Sunday
 "feeds": [{"id": "renfe_av_ld", "name": "…", "trains": 1382, "window": ["2026-11-26", "2027-09-29"],
            "file_date": "2026-11-27", "unofficial": false}],
 "params": {"change_min": 10, "walk_km": 1.5, "walk_kmh": 4.5, "access_km": 30, "access_kmh": 40},
 "rules": {"day": "…", "router": "…", "access": "…", "trains": "…", "ghost": "…"},
 "kinds": [{"id": "ld", "name": "…"}, {"id": "md", "name": "…"}, {"id": "cer", "name": "…"}],
 "lens": {"format": "duration", "scale": "linear", "domain": [45, 420], "ramp": ["#…"], "higher_is": "bad",
          "unit": "…", "description": "…", "note": "…", "null_label": "…",
          "values": [minutes | null],          // per cell: land hexes within 30 km of a station with a train to Madrid
          "station": [station index | null]},  // per cell: the station the value counts from
 "stations": [{"name": "Sevilla-Santa Justa", "x": 759.8, "y": 796.0, "cell": 16084, "stops": ["51003"],
               "trains": [35, 50, 130],        // distinct trains one can board there that day, by kind (ld, md, cer)
               "madrid": true,                  // only on a station inside the municipality of Madrid (best is null)
               "best": null | {"min": 156, "dep": "15:33", "arr": "18:09", "to": "Madrid-Puerta de Atocha-Almudena Grandes",
                               "changes": 0,   // changes of train (a walk is not one)
                               "legs": [["AVE 02151", "Sevilla-Santa Justa", "Madrid-Puerta de Atocha-Almudena Grandes"]]}}],
                               // a leg: [train label | null, from, to]; null is a walk ("a pie a …"), also a first one
 "links": [[a, b, trains]],   // hex links (a < b, neighbours) with passenger trains that day, each train once
 "ghost": [[a, b]],            // Adif track with none (E101)
 "matching": {"pairs": 1985, "abroad": 16, "unmatched": 16, "unmatched_pairs": [["Antequera AV", "Málaga María Zambrano"]],
              "ghost_runs": 8, "near_unmatched": 13, "short_runs": 38, "hs_ghost": 0},
 "cuts": [{"route": "R3", "from": "La Garriga", "to": "La Tor de Querol-Enveig"}]}  // lines with no journey to Madrid that day
```

Stations are sorted by trains, most first, and their names, `to` and `legs` are written as the feeds write them (E72);
a leg's label is the route and number, or the operator for Ouigo and Iryo ("Ouigo 6540", "Iryo 06083"). A station is in
Spain when its stop lies inside a SIANE municipality or within 500 m of one; one where no train can be boarded is left
out, except in Madrid.
The lens texts, rules, kinds and feed names are `Text` (overlay `transit.en.json`). `check` fails a link that is not
between neighbours or has a foreign end, a link both served and ghost, a station off land, a negative minute, a `values`
or `station` array of another length than the grid, a cell whose station and value disagree, and a journey faster than
the straight line at 350 km/h, a station with no train to board outside Madrid, and any `hs_ghost` (a high-speed ghost
link beside served high-speed track of the same line); it notes the coverage, the unmatched stop pairs, a feed whose
file ends less than 7 days after the day, and the file size.

**`traffic.json`** (Spain, `pipeline/build/spain_traffic.py`; loaded by `web/js/ext/traffic` the first time either
traffic lens opens and by the commerce advisor; 878 kB, 194 kB gzipped; DECISIONS E166, E167):

```jsonc
{"version": 1, "year": 2024, "vintage": "Mapa de Tráfico 2024 (Ministerio de Transportes) y aforos de Navarra 2024",
 "sources": ["mapa_trafico", "aforos_navarra"], "updated": {"mapa_trafico": "2025-12-09", "aforos_navarra": "2025-07-15"},
 "provinces": ["A Coruña", …],
 "segments": [["A-7", 29, 966.7, 968.5, 1.8, 59656, 29823, "MA-49-2", 2, 0]],
   // [road, province index, pk from, pk to, km, IMD | null, heavy IMD | null, station code | null,
   //  station type 0–5 | null (the code's last digit, Criterios técnicos §4.2), source 0 the State's map / 1 Navarra]
 "odd_heavy": [[3526, 5716, 5474]],   // [stretch, one of the station before, one of the station after] (E166 5b)
 "links": [[a, b, busiest stretch, stretch with the most heavy vehicles]],   // a < b, neighbours, one land end at least
 "cells": [[stretch, …] | null],   // per cell, busiest first: the stretches that mark the hex
 "lenses": {"road_traffic": {"format": "int", "scale": "log", "domain": [760, 120000], "ramp": ["#…"],
                             "higher_is": "neutral", "unit": "…", "description": "…", "note": "…",
                             "null_label": "…", "out_label": "…", "values": [int | null]},   // per cell, the highest IMD
            "road_trucks": {…the same keys, heavy vehicles…}},
 "out_cells": [cell, …],   // land cells of the País Vasco, Baleares and Canarias (out_label after any stretch)
 "totals": {"network_km": 26524.524, "km": 26523.7, "veh_km": 1.409e11, "heavy_veh_km": 2.04e10, "segments": 7259, "null_segments": 13,
            "navarra": 103, "navarra_km": 637.9}}   // the Ministry's length; km, vehicle-km and counts of the state network (src 0)
```

A stretch with no count (13, in Ceuta, Melilla and two of the A-7) is null, never 0, and draws as a dashed grey link.
`veh_km` is Σ IMD × km × 366. `odd_heavy` lists every stretch of a station whose heavy share is more than 3 times that
of the stations on either side on the same road and source, by pk; the number stays as the source gives it. Road and
province names are written as the Ministry and IDENA write them (E72). The lens texts are `Text` (overlay
`traffic.en.json`). `check` fails a link that is not between
neighbours or has a foreign end, a `cells` or `values` array of another length than the grid, a stretch index out of
range, a hex whose value is not the highest of its stretches, a stretch whose heavy count is above its total or whose
counts are not both null or both whole, a negative km, an `odd_heavy` that is not the rule's, a `network_km` other than
the Ministry's and a state network more than 1 % away from it; it notes the coverage, the stretches without a count,
the odd heavy shares and the file size.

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

## sources.json

The Almanac's bibliography (`pipeline/build/catalog.py`, run last): one entry per source of the registry, in its order.

```jsonc
[{"id": "ine_padron", "title": "…", "publisher": "…", "homepage": "https://…", "license": "…", "description": "…",
  "used_for": ["…"], "vintage": "…" | null,
  "files": [{"file": "2025/padron.csv", "url": "https://…", "retrieved": "2026-11-20T09:12:03Z", "sha256": "…", "bytes": 123}]}]
```

`files` are the raw files the source's latest `process()` used (its interim `files`), else every file of its manifest;
`Source.cite()` may group many files of one URL into one entry. A country with `source_files` (Spain, DECISIONS A306)
writes each entry with `"retrieved"` in place of `files`: the newest `retrieved` of its files (null without files). The
lists go to **`sources/files.json`**, `{"<source id>": [{"url", "retrieved", "bytes"}]}` in the order of sources.json,
one key per entry and no other: each file keeps only what «Fuentes» shows (`catalog.SHOWN`, A465), and its name and
`sha256` stay in the manifests and the source zip. It is in a folder of `data/`, so it has no language overlay. The map loads sources.json before its
first paint and `sources/files.json` the first time the Almanac's «Fuentes» page opens, or again on its next opening
after a failed load (`web/js/ui/pedia.js`, `loadSourceFiles`); the «Fuentes» page reads `s.files ?? files[s.id]`,
and «Novedades» dates a source by `s.retrieved` or, inline, its newest file. `check` takes both shapes: the keys of each entry, every inline file entry with `file`, `url`, `retrieved`, `sha256` and
`bytes`, and for the second shape every id in `sources/files.json`, no other id, each file with exactly `url`,
`retrieved` and `bytes`, and `retrieved` equal to the newest.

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

One row per county on the map (the lower 48 + DC, world.json `counties` order), **column-oriented**:

```jsonc
{
  "vintage": "ACS 2024 5-year",
  "fields": [{"key": "population", "label": "Population", "format": "int", "unit": "people", "higher_is": "neutral",
              "source": "acs_5yr", "description": "..."}],    // one entry per column, in column order
  "columns": ["geoid", "name", "state", "population", "land_km2", "density", "income", "home_value", "poverty",
              "median_age", "foreign_born", "bachelors", "broadband", "commute", "homeownership", "uninsured",
              "forest", "crop", "pasture", "developed", "cbsa", "cell"],
  "rows": [["01001", "Autauga County", "AL", 59285, 1539.6, 38.5, 69841, 197900, 0.11, 39.1, ...,  "33860"]]
}
```

`rows[i][j]` is column `columns[j]` of county i; `fields` describes each column (`fields[j].key == columns[j]`).
`format` is one of the lens formats plus `text` (geoid, name, state, cbsa) and `km2`; as in lenses, `pct` values are
**0..1 fractions**. County metrics are computed exactly as the matching lenses (lens id `age` → `median_age`, `home` →
`home_value`). `density` = ACS population ÷ Gazetteer land area (people / km²). Land shares (`forest`, `crop`,
`pasture`, `developed`, same groupings as world.json `pct`) are the mean of the hex shares over the county's sample
points (`_world.county_samples`: a hex counts once per sample of the county in it), `null` for small counties that no
sample hits. `cbsa` is the cities.json id of the metro/micro area the county belongs to (OMB delineation), or `null`
(not in a CBSA, or in one too small for ACS 1-year data and so not in cities.json). `cell` (format `int`) is a
representative US land cell: the one nearest the county's Gazetteer centre point, in its own state where possible, so a
county smaller than a hex can still be ringed and framed. `null` always means no data.

**Faith, wellbeing, disaster and veteran columns** (`pipeline/build/counties.py` `community_fields`; `fields` describe
each, same null rules), after `cell`, in this order: `faith` (float, adherents per 100 residents, 1 decimal; null for CT), `faith_tradition` (text: a `faith_tradition`
category id), `amenities` (float index, 1 decimal), `mhlth` (pct, PLACES age-adjusted frequent mental distress),
`loneliness` (pct, PLACES; null in about 845 counties of states PLACES 2025 left out), `disasters` (int, DR declarations
since 2000-01-01, 0 = none), `veterans` (int, `B21001_002`), `veterans_pct` (pct of civilians 18+), `armed_forces` (int,
ACS `B23025_006`), `armed_forces_pct` (pct of population 16+). A column whose source interim is missing is all null.
Categorical county columns are `text` (the category id), not `category`.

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
  each **under ~300 kB**); `citizens`, `districts`, `disasters` (and Spain's `fiestas`, `clima`) load on demand with `app.loadData(name)`.

### citizens.json (lazy)

Per metro, the citizen mix for the City View's person icons, from ACS 1-year (`acs_1yr`), built by
`pipeline/build/citizens.py`. Figures are computed in the pipeline with **largest-remainder rounding** (each row's
figures sum exactly to its `figures` count), so the frontend only draws icons. About 950 kB: load on demand.

```jsonc
{
  "version": 1, "vintage": "ACS 2025 1-year", "year": 2025, "sources": ["acs_1yr"],
  "figures": {"workforce": 20, "age": 10, "commute": 10},   // icons per row (education/nativity have no figures)
  "rows": {"workforce": "Employed civilians 16+ by occupation", "age": "…", "commute": "…", "education": "…", "nativity": "…"},
  "groups": {   // the categories of each row, in display order
    "workforce": [{"key": "executive", "label": "Executives & managers", "icon": "c-executive",
                   "lines": "C24010 004 (male lines; female = male + 36)"},
                  {"key": "engineer"}, {"key": "scholar"}, {"key": "healer"}, {"key": "service"}, {"key": "clerk"},
                  {"key": "farmer"}, {"key": "builder"}, {"key": "maker"}],
    "age": [{"key": "child"}, {"key": "young"}, {"key": "midlife"}, {"key": "elder"}],
    "commute": [{"key": "drove_alone"}, {"key": "carpool"}, {"key": "transit"}, {"key": "walk"}, {"key": "other"}, {"key": "home"}],
    "education": [{"key": "less_than_hs"}, {"key": "high_school"}, {"key": "some_college"}, {"key": "bachelors"}, {"key": "graduate"}],
    "nativity": [{"key": "born_in_state"}, {"key": "other_state"}, {"key": "native_abroad"}, {"key": "foreign_born"}]
  },   // every entry has "label", "lines" and a suggested "icon" id (c-*; not yet in icons.js: fall back to a person)
  "rule": {"specialist_high": 1.5, "specialist_low": 0.67, "min_share": 0.01, "max_high": 4, "max_low": 2, "text": "…"},
  "national": { /* a row for the US (geos 0100000US); "specialists": [] and no "reliable" */ },
  "cities": {"41940": { /* a row */ }}   // every cities.json id; a city absent from all five tables → null
}
// a row:
{
  "workforce": {"total": 1056000, "counts": {"executive": 211000, …}, "shares": {"executive": 0.2, …},
                "figures": {"executive": 4, …}} | null,      // null when Census left the CBSA out of C24010
  "age": {"total": …, "counts": {…}, "shares": {…}, "figures": {…}, "median": 38.4 /* B01002_001, or null */} | null,
  "commute": {"total": …, "counts": {…}, "shares": {…}, "figures": {…}} | null,   // workers 16+ (C08301_001)
  "education": {"total": …, "counts": {…}, "shares": {…}, "bachelors_plus": 0.57} | null,  // adults 25+
  "nativity": {"total": …, "counts": {…}, "shares": {…}, "foreign_born": 0.42, "born_in_state": 0.31} | null,
  "specialists": [{"row": "workforce", "key": "engineer", "share": 0.26, "national": 0.074, "ratio": 3.5}],
  "reliable": true   // false for micropolitan areas (1-year margins of error are large there; the UI greys them)
}
```

* `counts` are whole people (rounded estimates); `shares` = count ÷ `total`, 3 decimals; every category of a row is
  present (a category can be 0). A row is null when Census left the CBSA out of that table (2025: 15 cities have no
  C24010 row, 10 no C08301 row) — never zeros.
* `specialists`: categories of any row whose share is ≥ 1.5× (up to 4, strongest first) or ≤ 0.67× (up to 2,
  strongest first) the national share; categories under 1% both in the city and nationally are skipped as noise.
  Ratios are computed from unrounded shares. Use them for the up/down chevrons and the "great person" call-out.

Category → lines (C24010 male line, female = +36): executive 004; engineer 007; scholar 011; healer 016 + 020; service
019 − 020; clerk 027; farmer 031; builder 030 − 031; maker 034 (they sum to `C24010_001`). Age (B01001 male, female = +24):
child 003-006, young 007-012, midlife 013-019, elder 020-025. Commute (C08301): drove_alone 003, carpool 004, transit 008,
walk 009, other 010, home 011 (shares of workers, not of all people). Education (C15003): less_than_hs 002-009,
high_school 010-011, some_college 012-014, bachelors 015, graduate 016-018. Nativity (B05002): born_in_state 003,
other_state 004, native_abroad 002 − 003 − 004, foreign_born 013. All five sums were verified to equal each table's
total line on the national row. Labels are plain words (original names; no game's unit names).

### districts.json (lazy)

Real industry specialisation from BLS QCEW annual averages (`bls_qcew`, ~40 industry slices), as strategy-game
districts, built by `pipeline/build/districts.py`. 2025 QCEW publishes metros as totals only, so **metro values are
sums of member counties** (cities.json `counties`), and LQ = (metro jobs in the district's NAICS ÷ metro total covered
jobs) ÷ (the same US ratio). The total is QCEW industry 10, all ownerships. About 670 kB: load on demand.

```jsonc
{
  "version": 1, "vintage": "BLS QCEW 2025 annual averages", "year": 2025, "sources": ["bls_qcew", "ipeds"],
  "rule": {"min_lq": 1.25, "min_jobs": 1000, "min_share": 0.01, "specialty_lq": 3.0, "specialty_jobs": 5000, "specialty_share": 0.005, "max_per_city": 5,
           "harbor_needs_water": true, "badge_lq": 6.0, "badge_share": 0.03, "college_share": 0.15, "text": "…(quote this in the UI)…", "county_note": "…"},
  "catalog": [{
    "id": "campus", "name": "Campus", "icon": "d-campus", "color": "#4a7bd0",
    "naics": ["5417", "6113", "5415", "5132", "5182"],   // codes summed for the district's score
    "own": [1, 2, 3, 5],                                  // QCEW ownership codes summed
    "sub": {"5417": "Research labs", "6113": "Universities", "5132": "Software", …},  // the listed specialities
    "badge": {"id": "scientific", "label": "Knowledge city", "labels": {"6113": "College town", "5132": "Tech city", …}},
    "description": "…", "caveat": null        // e.g. encampment: "Civilian defense staff only; …"
  }],
  "industries": {"3344": {"title": "Semiconductor and other electronic component manufacturing", "us_emp": 380000}},
  "national": {"emp": 155732363, "avg_pay": 76000},
  "cities": {"41940": {
    "emp": 1180000, "avg_pay": 152000, "counties": [2, 2],      // [counties with a disclosed total, member counties]
    "top": [{"naics": "3344", "emp": 45000, "lq": 15.1, "avg_pay": 251000, "oty_pct": 0.021,
             "suppressed": 0, "lower_bound": false}],           // up to 8 fetched industries by LQ (≥ 1,000 jobs,
                                                                // all ownerships; the 2-digit 31_33/52/22 excluded)
    "districts": [{"id": "campus", "lq": 2.82, "emp": 157377, "share": 0.133, "avg_pay": 190000,
                   "sub": "5415", "sub_lq": 4.66, "sub_emp": 60000,  // strongest speciality (null if none ≥ 1,000 jobs, LQ > 1)
                   "sub_lower_bound": false,  // the speciality's own value is a lower bound (show ≥)
                   "via": "broad",            // "broad" (the district passes) | "specialty" (only a speciality does)
                   "strength": 101000,        // jobs above the national norm, emp − emp/LQ: the ranking key
                   "suppressed": 2, "lower_bound": true}],   // passing the rule, strongest first, ≤ 5
    "badge": {"id": "scientific", "label": "Tech city", "district": "campus", "basis": "qcew",
              "text": "Computer services: 4.7× the national share of jobs"}  // "≥4.7×" when a lower bound;
                                                    // "Seat of government"/"Capital city" only for capital metros
           | {"id": "scientific", "label": "College town", "district": "campus", "basis": "ipeds", "withheld": true,
              "text": "Pennsylvania State University: R1 research university enrolment equal to 34% …"}
           | null
  } | null},                                                    // null: no member county has QCEW data
  "counties": {"06085": {"emp": 1100000, "districts": [["campus", 2.9, 150000]]}}  // [id, lq, emp], same rule
}                                                               // (no Harbor water test), every county with a total
```

Districts (fixed ids, in this order; NAICS 2022):

| id | name | summed NAICS (own) | specialities (`sub`) | badge id |
|---|---|---|---|---|
| campus | Campus | 5417, 6113, 5415, 5132, 5182 (all) | research labs, universities, software, computer services, data hosting | scientific |
| commercial_hub | Commercial hub | 52 (all) | 5231 securities, 524 insurance | commercial |
| industrial_zone | Industrial zone | 31-33, 211, 2121 (all) | 3361 autos, 3344 chips, 3254 pharma, 3241 refining, 331 metals, 211 oil & gas, 2121 coal | industrial |
| harbor | Harbor | 483, 4883 (all) | shipping lines, port services | maritime |
| theater_square | Theater square | 711, 512, 516 (all) | arts & sports, film, broadcasting | cultural |
| entertainment_complex | Entertainment complex | 713, 721 (all) | 7132 casinos, 713 amusement, 721 hotels | entertainment |
| aerodrome | Aerodrome | 481, 4881, 3364 (all) | airlines, airport services, aerospace | aviation |
| government_plaza | Government plaza | 921-927 (federal, state) | offices, courts/police/prisons, benefits, economic agencies, 927 space | governmental |
| encampment | Encampment | 928110 (federal, state) | defense civilians | militaristic |
| aqueduct | Aqueduct & dam | 22 (all) | 2211 power, 2213 water | utility |

* **Rule** (also in `rule.text`): a district appears when its summed LQ ≥ 1.25 and it has ≥ 1,000 jobs or ≥ 1% of the
  metro's jobs (`via: "broad"`), or when one of its specialities has LQ ≥ 3 with ≥ 1,000 jobs (`via: "specialty"`, e.g.
  Houston's oil and gas inside an average-sized Industrial zone: `lq` is then below 1.25). Districts are ranked by
  `strength` (jobs above the national norm, the larger of the district's and its qualifying speciality's), so a small,
  extreme speciality does not outrank what most of a city does; up to 5. Harbor needs a footprint hex that is water or
  next to water, or that a world.json river crosses.
* **Badge** = the strongest district's `badge`, unless a listed district has LQ ≥ `badge_lq` (6) and ≥ `badge_share`
  (3%) of the metro's jobs, in which case the strongest such district (Huntsville, Alamogordo: Military town). So
  `badge.district` is one of the city's `districts`, not always the first. The label is the speciality's nickname
  (`labels[sub]`) when that speciality has LQ ≥ 3, else the district's generic nickname — one vocabulary of nicknames:
  Knowledge city, Finance city, Factory town, Port city, Arts city, Resort city, Air hub, Government town, Military
  town, Utility town. A Government plaza in the national capital (cities.json `capital`) is "Capital city".
  `basis: "ipeds"`: when no Campus district passes because BLS withheld some of a member county's Campus rows, and R1
  universities' IPEDS 12-month enrolment is ≥ `college_share` (15%) of the metro's population, the badge is
  "College town" (`district: "campus"`, `withheld: true`; the campus is *not* in `districts`; State College, Ithaca,
  Champaign, Ames …). null when no district passes and no such rule applies ("diversified").
* Suppressed county rows (`disclosure_code` N, published as 0) are left out of the sums: `suppressed` = how many member
  counties had a withheld part of that value, `lower_bound` = suppressed > 0 (the UI shows "≥"). A value with no
  disclosed county at all is null, never 0. Big single employers are often withheld (e.g. the University of Michigan in
  Ann Arbor, Penn State), so Campus undercounts some college towns.
* Encampment here is QCEW NAICS 928110 (civilian DoD staff and state Guard employees). Uniformed troops come from
  military.json `cities`: the City View shows an Encampment when either file has one, with military.json's tier label.
* QCEW leaves out the self-employed, most farm workers, railroads and uniformed military; jobs are counted where the
  employer's establishment is, not where workers live.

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

**Spain** (`pipeline/build/spain_trade.py`, `eptmc`; DECISIONS A30, F36) writes the same file in tonnes, about 16 kB
plus the `trade.en.json` overlay:

```jsonc
{
  "version": 1, "vintage": "EPTMC 2025", "year": 2025, "sources": ["eptmc"],
  "updated": "2026-11-16",                             // the workbook's Last-Modified: the licence asks to show it
  "measure": "tons",                                   // absent in the US file = value; render/art/improvements.js routeSize()
  "rule": "Los 30 mayores flujos de mercancías por carretera entre las 15 comunidades autónomas peninsulares …",
  "path_note": "La EPTMC da la comunidad de carga y la de descarga, no el recorrido: …",
  "units": {"tons_k": "miles de toneladas", "tkm_m": "millones de toneladas-kilómetro"},
  "modes": [{"id": "truck", "name": "Carretera"}],     // one mode: the advisor hides the mode bar
  "commodities": {"0": "Productos agrícolas y animales vivos", "…": "…"},   // the 10 NST/R chapters of table 7.5
  "national_k": {"interregional": 402640.3, "intra": 1177887.7, "intl_sent": 46285.3, "intl_received": 35055.4},
  "zones": [{"id": "13", "name": "Comunidad de Madrid", "short": "Madrid", "kind": "community", "provinces": ["28"],
             "significant": true,                       // false for 04, 05 and "18+19" (Ceuta y Melilla): no routes, anchor null
             "anchor": {"cell": 9144, "x": 960.0, "y": 450.3, "city": null},
             "partners": [["08", 40642.9, "truck"]],    // top 5, both directions, communities with published flows
             "totals_k": {"within": 70692.4, "sent": 42157.9, "received": 55299.7, "intl_sent": 2050.3, "intl_received": 2731.6},
             "goods_k": {"sent": [/* 10 */], "received": [/* 10 */]}}],   // sorted by id
  "routes": [{"a": "08", "b": "13", "rank": 1, "tons_k": 40642.9, "ab_k": 23687.1, "ba_k": 16955.8,
              "tkm_m": 3270.6, "haul_km": 80,            // round(tkm_m × 1000 / tons_k)
              "modes": {"truck": 1.0}, "top_mode": "truck", "top_commodity": null}]   // no path: a straight line
}
```

* **Zones**: the 17 communities and Ceuta y Melilla together (`18+19`), as the survey publishes them; the cells are
  those of their provinces (world `states[owner].fips`). `within` includes intramunicipal trips; `intl_*` are Spanish
  trucks only (table 6.3). A zone without published flows has no anchor (`null`): nothing is drawn from it.
* **null** in `totals_k`, `goods_k`, `partners` and the routes is a cell the workbook leaves without a figure: `..`
  (not significant, as its footnote says), or `.` and `-`, which it does not define. None of them is read as zero, so
  null does not tell nil from not published; the UI shows «–» and its caveat says so.
* **Routes**: pairs of significant communities with both directions published, summed; the 30 largest by tonnes
  (an editorial cut). No `path`: the survey gives where goods are loaded and unloaded, not the road.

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
* Spain's file (`pipeline/build/spain_wonders.py`, rules `world_heritage`, `national_park`, `great_university`,
  `cathedral`) adds `source` to each rule, the source id its wonders come from (`RULE_SOURCE`: `wikidata_es`,
  `oapn_parques`, `siiu_universidades`, `wikidata_es`); the file's `sources` list is made from it. An expedition card
  cites a wonder by its rule's `source` (DECISIONS E311).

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

### clima.json (lazy, Spain)

Built by `pipeline/build/spain_clima.py` (`COUNTRIES = ("es",)`) from `aemet_rocio` (AEMET's ROCIO daily grid, averaged
over 1991-2020 by spainciv), `omm_normales_es` (the WMO 1991-2020 normals of AEMET's 83 stations) and
`aemet_normales_provincias` (AEMET's official 1991-2020 province normals). Loaded by the climate of the month
(`web/js/ext/clima`) when its panel first opens. About 1.4 MB.

```jsonc
{
  "version": 1, "vintage": "1991-2020",  // the ROCIO grid's period
  "provinces_period": "1991-2020",        // the province normals' period (aemet_normales_provincias): the diagram's
  "sources": ["aemet_rocio", "omm_normales_es", "aemet_normales_provincias"],
  "rules": {"grid": Text, "province": Text, "station": Text, "frost": Text, "tropical": Text, "sun": Text, "rain": Text},
  "cells": [int],                  // land hexes with a grid value, ascending
  "points": [int],                 // per cells[k]: grid points averaged (0 = the nearest point within one grid spacing)
  "grid": {"tmax": [[number|null × len(cells)] × 12], "tmin": …, "prec": …, "frost": …, "tropical": …},  // °C, mm, days
  "provinces": {"09": {"tmed": [12], "tmax": [12], "tmin": [12], "prec": [12]}, …},   // AEMET, 52 INE codes
  "peninsular": {"tmed": [12], "prec": [12]},  // AEMET's "ESPAÑA PENINSULAR": the month strip's bars
  "stations": [{"wmo": "08075", "aemet": "2331" | null, "name": "Burgos Aeropuerto", "province": "09", "lon", "lat",
                "alt", "coords": "aemet" | "wmo", "cell", "tmed": [12], "tmax": [12], "tmin": [12], "prec": [12],
                "frost": [12], "sun": [12] | null}],
  "domains": {"temp": [lo, hi], "prec": [lo, hi], "frost": [lo, hi], "tropical": [0, hi], "sun": [lo, hi]}
}
```

* The mean temperature of a hex is (tmax + tmin) / 2, worked out in the browser (`ext/clima/season.js`), as AEMET derives
  its own 1991-2020 mean-temperature maps. A grid point-month with a missing day in any year is null.
* A land hex not in `cells`, or null for a month, takes its province's AEMET normal for temperature and rain; frost has no
  province figure. A hex's province is world.json `owner` → states.json `fips`.
* Frost on the grid is days with a minimum ≤ 0 °C; the stations' `frost` counts days < 0 °C (the WMO's rule).
* `tropical` (tropical nights) is days with a minimum > 20 °C on the grid, as AdapteCCa's `tasminNa20` counts them. Like
  frost it has no province figure, and no station counts it.
* `sun` exists only for the 76 stations that measure it; it is never spread to other hexes.
* The interims carry one more variable clima.json does not read (`GRID_VARS` and `STATION_VARS` are explicit):
  `aemet_rocio`'s regions have `wet` ([12] per point: mean days a month with ≥ 1 mm, null on the same point-months as
  `prec`) and `omm_normales_es`'s stations have `wet` (WMO parameter 2, days with ≥ 1 mm, [12] or null). Both feed the
  `paraguas` lens (below).
* `domains`: the 0.2nd-99.8th percentile of the hex values over all 12 months (temperature rounded outward to whole
  degrees), and the lowest to the highest station value for sunshine, so the twelve months share one colour scale. Under
  2 % of any month's land hexes fall beyond the ends (tests/test_clima.py), and those are drawn in the end colours.
* `rules` are bilingual (`tr`; the English overlay is `clima.en.json`). Station names are those of AEMET's station
  pages without a leading "Estación de"; a station without a page takes the `nombre` of
  `pipeline/sources/es/data/aemet_estaciones_omm.csv` (Rota, Base Naval).
* `check` fails on a station off its province or over 15 km from its hex, warns on a province whose grid means are off
  AEMET's normal, and lists the five largest station-vs-hex gaps in mean temperature (on the Canaries a hex runs up the
  slopes, up to 4 °C colder than the coastal station).

**`paraguas`, «Paraguas sí o no»** (group `land`, in lenses.json; `pipeline/build/spain_paraguas.py`, DECISIONS A110,
E323-E326). A categorical lens: `format` `category`, `icon` `l-umbrella` (the raindrop `l-rain` is «Lluvia» of Clima
del mes), `unit` «días al año con 1 mm o más», `source` `aemet_rocio`, `also_sources` `["omm_normales_es"]`, no
national figure. `days`: each hex's days a year with 1 mm or more, the sum of its twelve monthly means of `wet` (grid
points inside the hex, or the nearest within one spacing, as clima.json's `cells`) rounded with halves up; null without
a grid point (`null_label`). `values`: the index of the hex's verdict, the last category whose `min` its days reach.
`categories`, our convention cut at round day counts (E325), from the fewest days up, each with its `min` and its
`answer` (the verdict without the cut); `name` writes the cut, so the legend and the tooltip's value line give it:

| id | min | name (es) | name (en) |
|---|---|---|---|
| `ni_lo_saques` | 0 | Ni lo saques (menos de 40 días) | Leave it at home (under 40 days) |
| `no` | 40 | No (40-59 días) | No (40-59 days) |
| `segun_el_dia` | 60 | Según el día (60-89 días) | Depends on the day (60-89 days) |
| `si` | 90 | Sí (90-129 días) | Yes (90-129 days) |
| `no_salgas_sin_el` | 130 | No salgas sin él (130 días o más) | Don't go out without it (130 days or more) |

`note` says it counts rainy days a year and names «Lluvia» (Clima del mes), which counts millimetres a month; the note
of «Lluvia» names this lens back by its title (`clima.note.prec`, from `app.lensById`). Three more keys, read by
`web/js/ext/paraguas`, which sets the lens's `tip(i)`:

```jsonc
"stations": [{"cell": 2667, "name": "A Coruña", "days": 127.3}],  // the 83 WMO stations, on their hex (clima's rule)
"station_gap": {"median": 9.6, "min": -0.1, "max": 36.5, "n": 83,  // hex − station days; the description quotes it all
                "relative": 0.16,                                  // median of hex ÷ station − 1
                "bands": [{"min": 0, "median": 7.0, "n": 14}, …],  // median gap by the station's step, empty steps out
                "pearson": 0.98, "spearman": 0.97},                // hex against station
"year_days": 365.25                                                // «uno de cada N días» = year_days ÷ the hex's days
```

The tooltip adds «128 días al año con 1 mm o más · uno de cada 2,9 días» and, on a station's hex, the station's figure,
with its own verdict («con su cifra: «No»») when that is not the hex's. `check(web_dir)` fails `days` outside 0..366,
a value that is not the verdict of its days, categories that are not `VERDICTS`, under 99 % of the land hexes with
days, a station off the land, a `station_gap` that is not the one the days and stations give, and a description that
does not quote its median; its PASS line counts the land hexes in each step. A station more than 35 days from its hex
is a WARN, or a NOTE with its reason when `EXPLAINED` lists it (Santa Cruz de Tenerife); an `EXPLAINED` station that is
no longer that far fails.

### migration.json (lazy, Spain)

Built by `pipeline/build/spain_migration.py` (`COUNTRIES = ("es",)`) from `ine_migraciones` (INE's Estadística de
Migraciones y Cambios de Residencia, tables 69742, 69767 and 69764), `ine_padron` and `siane`. Loaded by
`web/js/ext/migration` the first time its panel opens. About 570 kB, 64 kB gzipped. The English overlay
(`migration.en.json`) carries the lens texts.

```jsonc
{
  "version": 2, "year": 2024,               // the latest year in all three tables; 2 dropped the lenses' ramp
  "license": "CC BY-SA 4.0",                      // Gipuzkoa's buildings are in it (E711)
  "vintage": Text, "sources": ["ine_migraciones", "ine_padron", "siane"],
  "min_residents": 5000,                     // a municipality with this many on 1 January `year` is its own unit
  "provinces": [{"fips": "28", "in": 100342, "out": 113335,   // world.states order; moves from and to other provinces
                 "residents": 7069373,                         // mean Padrón of 1 January year and year + 1
                 "internal": {"total": -12993, "spanish": -3148, "foreign": -9845},   // 69764, with other provinces
                 "abroad": {"total": 113964, "spanish": 5141, "foreign": 108823}}],   // 69764, with other countries
  "flows": [[int × 52] × 52],               // flows[i][j] = moves from province i to province j, diagonal 0
  "units": [{"code": "42173" | null, "name": "Soria" | null, "province": "42",   // code null = the rest of the province
             "internal": -224, "abroad": 685, "residents": 40888}],             // 69767; signed sums for a rest
  "cell_units": [[int, …] | null],          // per cell: up to 3 unit indices, the most residents first
  "lenses": {
    "migration_internal": {"unit": Text, "description": Text, "note": Text, "domain": [-m, m],
                           "values": [number | null]},   // per cell, 1 decimal, per 1,000 residents; null off land only
    "migration_abroad": {…},                // the same keys and domain; both ramps are model.js RAMPS.rate
    "migration_flows": {"description": Text, "note": Text}   // its values are built in the browser
  }
}
```

* A unit's rate is its balance × 1,000 ÷ its residents; every municipality takes its unit's rate, and a hex the
  population-weighted mean of its municipalities' rates with the density lens's weights (`spain.population_weights`).
* A municipality's `internal` balance is with every other Spanish municipality, its own province's too; a province's
  `internal` is with the other provinces only. Summed over a province, the municipal balances give the province's
  (`process` checks it).
* `domain` is ±the 98th percentile of |value| over both lenses' land hexes, rounded up (`lenses.nice`), so the two
  lenses compare on one scale.
* `check` fails on a matrix that is not 52 × 52, a negative flow or a non-zero diagonal; a row or column sum ≠ `out` or
  `in`; `in − out ≠ internal.total`; interior balances that do not add up to 0; Spanish + foreign ≠ total; a values
  array whose length is not the grid's, a null on land or a value at sea; an asymmetric domain; a `cell_units` index
  out of range; and a hex held by one unit whose value is not that unit's rate. It reports the file size.
### proyecciones.json (lazy, Spain)

Built by `pipeline/build/spain_proyecciones.py` (`COUNTRIES = ("es",)`) from `ine_proyecciones` (INE, Proyecciones de
Población 2026-2076, published 17 June 2026) and the Padrón year of `ine_padron`. Loaded by the projections panel
(`web/js/ext/proyecciones`) when it first opens. About 32 kB.

```jsonc
{
  "vintage": Text, "edition": [2026, 2076], "published": "2026-06-17",
  "base_note": Text,            // the projection starts from INE's provisional 1-1-2026 population, not the Padrón
  "years": [2026, …, 2041],     // the years INE projects by province
  "provinces": [{"fips": "15", "total": [int × years], "spain_born": [int × years], "abroad": [int × years],
                 "old65": [share × years]}, …],   // world.json `states` order: province k is the hexes whose owner is k
  "nation": {"total", "spain_born", "abroad", "old65"},  // Spain, same shape
  "national": {"years": [2026, …, 2076],
               "scenarios": [{"id": "central", "total": [int × national years]}, …],  // the 8 INE scenarios, central first
               "immigration": [int × 50], "emigration": [int × 50]}               // the central scenario's flows, 2026-2075
}
```

* A projection is INE's scenario if current demographic trends hold, not a forecast; INE projects nothing below the
  province, so the lenses give every hex its province's value.
* INE publishes decimals so its tables add up; populations are rounded to whole people and shares to 4 digits, so the
  provinces add up to Spain within one person each.
* Scenario ids: `central`, `fertility_high`, `fertility_low`, `migration_high`, `migration_low`, `both_high`,
  `both_low`, `migration_zero`. INE publishes them for Spain only.
* `check` fails on a series of the wrong length, a share outside [0, 1] or provinces that do not add up to Spain, and
  warns when a province's 2026 base is more than 5 % off its Padrón population in states.json (a wrong code would be).
### hacienda.json (lazy, Spain)

Built by `pipeline/build/spain_hacienda.py` (`hacienda_doc`, written by spain.py) and loaded by the Economy advisor's
«Hacienda» section (`web/js/ext/advisors/views/hacienda.js`) when the advisor opens; a map that does not list the
file in its page settings (`data`) never asks for it, so the US advisor is unchanged. About 36 kB; its only texts are
the slice names of `budgets.sides`, in the `.en.json` overlay. Amounts in euros, shares 0–1 (`cien`: euros of every
100), provinces by INE code (all 52).

```jsonc
{
  "irpf": {"year": 2024, "updated": "2026-10-09", "source": "aeat_irpf_municipios",
           "spain": {"declarations", "tax", "gross_income", "per_return", "share"},  // common regime, non-residents in
           "provinces": {"28": {…the same…}, "01": null, "20": null, "31": null, "48": null}},  // foral: not covered
  "budgets": {"year": 2024, "updated": "2025-12-16", "source": "conprel_liquidaciones",
              "sides": {"gasto"|"ingreso": {name, base, slices: [{id, name, codes, note?}]}},  // as hacienda_cien.json
              "spain": {"spending", "taxes", "residents_reporting", "residents", "reporting", "municipalities",
                        "cien": {"gasto": {id: € of 100, 2 decimals}, "ingreso": {…}}},  // chapters 1-9; {} if none report
              "provinces": {"pp": {…the same…}}},
  "debt": {"date": "2025-12-31", "updated": "2026-06-30", "source": "deuda_viva_ayuntamientos",
           "spain": {"debt", "residents", "per_capita", "unassigned"},  // unassigned: the reconciliation with the BdE
           "provinces": {"pp": {"debt", "residents", "per_capita"}}}
}
```

The advisor's «Cada 100 €» shows Spain's `cien` and, after a click on a province's row, that province's with Spain's
figure beside each slice, one side at a time. `hacienda_irpf.json` and
`hacienda_municipios.json` (same builder, lazy, about 48 and 122 kB gzipped, with empty English layers) are the
`places_from` files of the five lenses: `{"lines", "vars"?, "rows": [row, …], "labels": [per hex: [indices into rows] |
null]}` (A470).

* `spending` and `taxes` add up the municipalities with a 2024 liquidation; per inhabitant is ÷ `residents_reporting`
  (their Padrón of 1-1-2024), and `residents_reporting` ÷ `residents` is the share of the province covered. These are
  not the ministry's national tables, which raise the reporting entities to the whole population.
* `municipalities` counts the map's municipalities (SIANE), `reporting` those with a liquidation.
* `debt.residents` is the Padrón of 1-1-2025 of every municipality.

### hacienda_cien.json and hacienda_cien_municipios.json (lazy, Spain)

Built by `pipeline/build/spain_cien.py` (called from `spain_hacienda.build`, written by spain.py) and loaded by
`web/js/ext/cien` the first time the lens «Cada 100 € del ayuntamiento» (`cada_100`) opens; a map that does not list
`hacienda_cien` in its page settings gets neither the lens nor a request. lenses.json carries nothing of it. About 230
and 322 kB gzipped (`spain_cien.CIEN_GZIP_BUDGET`, checked); the texts are in `hacienda_cien.en.json`.

```jsonc
// hacienda_cien.json
{
  "year": 2024, "updated": "2025-12-16", "source": "conprel_liquidaciones",
  "sides": {"gasto": {"name": Text, "base": Text,
                      "slices": [{"id": "fiestas", "name": Text, "codes": ["338"], "note"?: Text}, …]},   // 13
            "ingreso": {…}},                                                                             // 8
  "spain": {"gasto": {id: € of every 100, 2 decimals}, "ingreso": {…}},
  "parts": [[[county, residents], …], …],      // per land hex (land rows, A467), its municipalities (world.json counties index), most first,
                                              // those without a liquidation too; residents: its Padrón spread
                                              // evenly over its land (spain.py's weights), rounded
  "hex": {"gasto": {id: [tenths of a € of every 100 | null] per land hex}, "ingreso": {…}},
  "domain": {"gasto": {id: [0, whole €]}, "ingreso": {…}},   // 0 to the 98th percentile of the slice's hexes, rounded up
  "reporting": {"municipalities": 6855, "of": 8132},
  "description": Text, "note": {"gasto": Text, "ingreso": Text}, "null_label": Text   // the legend's note per side
}
// hacienda_cien_municipios.json: one row per town hall with a liquidation
{"columns": ["county", "gasto.<id>"…, "ingreso.<id>"…, "spending", "income", "residents"],
 "rows": [[county, hundredths of a € of every 100 | null…, € spent, € taken in, Padrón 1-1-2024 | null], …]}
```

* A code belongs to the slice of the longest code in `spain_cien.SLICES` that starts it: spending by programme group
  (Orden EHA/3565/2008), income by article with article 11 split into its concepts (112-114 are the IBI). Both sides
  are chapters 1 to 9 as liquidated, so loans taken and repaid are in; negative slices are kept as published.
* A hex's value is Σ f·slice ÷ Σ f·total over its municipalities with a liquidation, f the share of each one's
  territory in the hex (spain.py's weights, which spread each Padrón evenly over the municipality's land): the euros
  pooled, not a mean of shares. Null without any.
* `spain` and hacienda.json's `cien` add euros over the town halls with a liquidation, never shares.
* Names come from world.json's `counties`, so the rows carry only the county index. A municipality's share is null
  when its side adds up to zero or less.
* The build fails a municipality's hex off the land; `spain_cien.check` fails a slice without one value per land hex, slices other than SLICES, columns
  other than the builder's, a row count unlike `reporting`, or a file over its gzip budget.

### parecidos.json (lazy, Spain)

Built by `pipeline/build/spain_parecidos.py` from the built `lenses.json`, `states.json`, `world.json` and
`habitantes.json`, the province polygons of `siane`, `ine_padron` and the province tables of the sources in
`PUBLISHED`, and loaded by the Explorer's «Parecido no es causa» section (`web/js/ext/advisors/views/parecidos.js`)
when the Explorer opens; a map that does not list the file in its page settings (`data`) loads neither the file nor
the module. About 100 kB; its texts (reasons) are in the `.en.json` overlay. Lens names are
never copied: the browser takes them from the lenses.

```jsonc
{
  "version": 1,
  "provinces": ["15", "02", …],                       // INE codes in world.states order (52)
  "excluded_provinces": {"51": Text, "52": Text},     // Ceuta and Melilla: why they are out
  "control": {"lens": "density", "basis": "padron_area", "values": [float|null ×52], "log": true},
                                                      // Padrón residents ÷ km² of the SIANE polygons (sinusoidal)
  "coverage": 0.95,                                   // share of residents (or hexes) a province's hexes must hold
  "log_span": 10,                                     // max ÷ min from which a lens is compared in log10
  "lenses": [{"id": "income", "basis": "residents"|"hexes"|"per_100k"|"published", "log": false,
              "values": [float|null ×52],             // the province figure, 4 significant digits
              "resid": [float|null ×52],              // over the line of the (log) figure on log density; null for 51, 52
              "r_control": 0.308, "n": 50}],
  "left_out": [{"id": "surgery_wait", "rule": "category"|"control"|"declared"|"undeclared"|"coverage"|"community"|"ties",
                "reason": Text}],
  "trivial": [{"kind": "same_source"|"derived"|"same_thing", "lens_ids": [id, …], "reason": Text}],  // compared lenses only
  "pairs": {"columns": ["a", "b", "n", "r", "lo", "hi", "pr", "plo", "phi"],   // a, b: indexes into lenses
            "rows": [[0, 4, 50, 0.908, 0.842, 0.947, 0.901, 0.83, 0.943], …]},  // by |r| descending, 3 decimals
  "tested": 1047,                                     // = len(rows)
  "n_range": [45, 50],                                // the smallest and largest n of the pairs
  "r_crit": 0.278,                                    // tanh(1.96/√(n−3)) at the largest n
  "r_crit_max": 0.294,                                // the same at the smallest n
  "agreement": [{"lens": "crime", "source": "balance_criminalidad", "median": 0.0022, "max": 0.0293, "worst": "44"}, …]
}
```

* `lo`/`hi` and `plo`/`phi` are 95 % Fisher intervals, with n − 3 and n − 4 (one control).
* A pair's sample is the provinces with a value in both lenses, 51 and 52 out; `pr` uses r with density on that sample,
  so it equals the r of the two `resid` columns when both lenses cover the same provinces (check: within 0.02).
* `published` lenses take the source's own province figure (`PUBLISHED`): their hexes are drawn towards Spain's rate.
* `agreement`: |hex-made − published| ÷ published over the provinces with both, for every other lens of `PUBLISHED`
  (ten today).

### pmp.json (lazy, Spain)

Built by `pipeline/build/spain_pmp.py` (written by spain.py) from `pmp_entidades_locales` (F128) and loaded by the
Economy advisor's «Hacienda» section after hacienda.json, only where the page settings list it (`data`), so the US
advisor never asks for it. Counts of town halls, whatever period each one reports (the month for the cesión cities,
the quarter for the rest); no mean of days. Provinces by INE code (all 52).

```jsonc
{
  "source": "pmp_entidades_locales", "year": 2026, "quarter": 3, "month": 9, "updated": "2026-11-17",
  "limit": 30,                                      // days (Ley 9/2017 art. 198.4)
  "aggregates": {"cesion_month": 28.92, "variables_quarter": 30.86, "eell_quarter": 27.15},  // the ministry's, every local entity
  "spain": {"municipalities", "reporting", "no_operations", "over_limit", "over_60", "residents", "residents_reporting"},
  "provinces": {"pp": {…the same…}}
}
```

* `municipalities` counts the map's municipalities, `reporting` those that sent a PMP, `no_operations` those of them
  with no payment and no pending invoice (PMP 0 by the ministry, no figure on the map).
* `over_limit` and `over_60` count the town halls with operations whose PMP is strictly over 30 and over 60 days.
* `residents` and `residents_reporting` are the Padrón of 1-1-2025 of all and of those that reported.
* `spain_pmp.check` fails a Spain that is not the sum of its provinces, counts out of order (`over_60 ≤ over_limit ≤
  reporting - no_operations ≤ reporting ≤ municipalities`) and a hex whose value and tooltip lines disagree: a hex has
  a value exactly when one of its `hacienda_pmp` lines gives a figure.

`hacienda_pmp.json` (same builder, lazy) is the lens's `places_from` file, rows (A470, `vars.month` the cesión
cities' month) and labels with one line per municipality of the map, checked with the other `places_from` files by
`spain_hacienda.check`.

### deuda_anos.json (lazy, Spain)

Built by `pipeline/build/spain_deuda_anos.py` (written by spain.py) from `deuda_viva_cierre_conprel` (F164) and
`conprel_liquidaciones`, and loaded by the Economy advisor's «Años para pagar la deuda» (views/deudaAnos.js) after
hacienda.json, only where the page settings list it (`data`). Sums of the town halls with a liquidation, never the
ministry's raised totals; no town hall is named. No text, so its `.en` overlay is empty. Provinces by INE code (all 52).

```jsonc
{
  "year": 2024, "debt_date": "2024-12-31", "debt_updated": "2025-08-07", "conprel_updated": "2025-12-16",
  "bands": [1, 5, 10], "sources": ["deuda_viva_cierre_conprel", "conprel_liquidaciones"],
  "spain": {"debt": 17098861018, "saving": 9812076921, "years": 1.74, "reporting": 6855, "municipalities": 8132,
            "no_savings_sum": false, "no_debt": 4357, "no_savings": 250,
            "classes": {"no_debt": 4357, "under_1": 1154, "1_5": 843, "5_10": 151, "10_plus": 100, "no_savings": 250}},
  "provinces": {"pp": {…the same; "years": null where no town hall reported (Álava)…}}
}
```

* `debt` and `saving` (€) add the town halls with a liquidation; `years` is their ratio, null when none reported or
  when their savings add up to zero or less; `no_savings_sum` is true only in the second case (the advisor says «sin
  ahorro» there and «sin dato» in the first). The advisor shows `reporting` ÷ `municipalities` beside the years («Informan»).
* `classes` counts those town halls by their own class and adds up to `reporting`.

`hacienda_deuda_anos.json` (same builder, lazy) is the lens's `places_from` file, rows (A470, `vars.year` the
liquidations' year) and labels with one line per municipality of the map, checked with the other `places_from` files by
`spain_hacienda.check`.

### consejeros_<key>.json (lazy, Spain)

Built by `pipeline/build/spain_consejeros.py` (`COUNTRIES = ("es",)`, `RUN_LAST`, after the catalog) for the 11
ministries (`economy`, `energy`, `hacienda`, `knowledge`, `land`, `military`, `culture`, `people`, `prosperity`,
`commerce`, `explorer`), with an `.en` overlay. Nothing is downloaded: every figure is read from a web data file the
Spain build already wrote (REQUIRES), through the measures of `consejeros_es.MEASURES`. The roster and the real
quotes come from `pipeline/sources/es/data/consejeros_citas.json` (and `consejeros_citas_ejercito.json` for the three
Ejército quotes), the lines from `consejeros_frases.py`. Loaded by `web/js/ext/advisors/core/voice.js` when an
advisor opens (and by the Economy panel's «Hacienda» section), only where the page settings list the file (`data`):
the US never asks for it. About 9 kB each, 4 kB of overlay.

```jsonc
{
  "version": 1, "ministry": "hacienda", "advisor": "economy", "section": "hacienda",  // section null but for Hacienda
  "name": "Hacienda",
  "characters": [{
    "id": "francisco-de-quevedo", "name": "Francisco de Quevedo", "kind": "historico",  // or "literario"
    "initials": "FQ", "tagline": "Madrid, 1580-1645; …", "fit": "Satirizó el poder del dinero…",
    "quote": null | {
      "text": "Nace en las Indias honrado, / …",     // shown in the page's language, without outer quotation marks
      "original": "Nace en las Indias honrado, / …",  // as written, in original_lang
      "original_lang": "es",                         // es | gl | ca | la
      "work": "Poderoso caballero es don Dinero",    // en: “…” or the English title; a document we name, translated
      "locator": "letrilla satírica, estrofa 2",
      "url": "https://es.wikisource.org/…",
      "translator": null | {"name": "John Ormsby", "year": 1885},  // the published English translation
      "cited_in": null | "leída en …"                 // where a quote read second-hand was read
    },
    "trait": {                                       // consejeros_caracter.doc (DECISIONS A216, F208): our reading
      "id": "audaz",                                 // one of consejeros_caracter.TRAITS; caracter.js reads its rule
      "word": "audaz",                               // the adjective in the character's gender; en: "bold"
      "rule": "Pide encargos de tres condiciones.",  // the requests it may ask, without a figure (E516)
      "evidence": "Satirizó el poder del dinero",    // words copied from `fit` or the shown quote, in each language
      "from": "fit"                                  // the text they are copied from, the same in both: "fit" | "quote"
    }
  }],
  "lines": [{                                        // in turns: c1-l1, c2-l1, …, c1-l2 (every character the same count)
    "id": "francisco-de-quevedo-1", "character": "francisco-de-quevedo",
    "text": "Poderoso caballero es don Dinero, y en Madrid …",   // one figure, rounded (say_value, DECISIONS E370)
    "fact": "Madrid: 8191 €. Según la Agencia Tributaria (2024).",  // the exact figures, the rank, the source and year
    "measure": "prov.irpf", "op": "max",             // max | min | rank | national
    "level": "province",                             // spain | province | urban_area | site | hex | route
    "value": 8191, "values": [5395],                 // values: the other end's or Spain's figure, in the fact only
    "source": "aeat_irpf_municipios", "also_sources": ["…"],   // sources.json ids; also_sources only when needed
    "year": 2024,                                    // the data year, from the source's vintage; null when the vintage
                                                     // is a span or a release date (PVGIS 2005-2023): the fact has none
    "caveat": null | "cuota líquida media por declaración; sin las cuatro provincias forales…",
    "lens": null | "irpf",                           // a lenses.json id the line's figure can be seen on
    "open"?: {"lens": "atardecer", "sol": "mediodia", "dia": "2026-12-25"},  // hash keys of a lens with its own panel:
                                                     // its button opens that view through the link (E412)
    "place": null | {"states": [28], "cells": [], "cell": 9144},  // states.json indices, hexes, the place's hex
    "names": ["…"]                                   // proper names the text says as their source writes them, when any
  }],
  "sources": ["aeat_irpf_municipios", "…"]
}
```

* `place.cell` is always a land hex: a province's most populated hex (`habitantes.json`), an urban area's or a site's
  own hex.
* A `hex` line reads a lens's values, except `hex.clock_lead` (source `hora_oficial`, the browser's «Sol y reloj»): the minutes official
  winter time runs ahead of the mean sun at the hex's centre, `60 × offset - 4 × longitude`, with the centre from
  world.json's grid and projection and the offset 0 west of 12° W (the Canaries), as `ext/sun/solar.js` `zoneOf`.
* `place` covers every place the line names: both ends of a comparison, both places of a tie.
* A province line never names or counts Ceuta or Melilla, and its caveat says so when either would have come first
  (or, in a comparison of the two ends, past either end); a hex of either is "a hex of the autonomous city of …".
* Two places that tie at the figure as written are both named; more than two, and the line is left out and reported.
  A figure that would read 0 (0,0 %) when it is not zero leaves the line out too.
* The caveat also names the places a ranking leaves out for want of a figure ("sin dato de Bilbao"), unless the measure
  declares its own exclusion, and an urban area that AUDES calls something else than its core municipality (Jerez de
  la Frontera, the «área urbana de la Bahía de Cádiz»).
* No measure reads a yield spain.py shares out below the level its source publishes (`consejeros_es.APPORTIONED`:
  Science, R&D staff that INE gives by autonomous community only).
* `spain_consejeros.check`, on a map whose world.json country is Spain, compares each file and its overlay whole with
  what the data and the lines give today (texts, notes, characters, quotes and figures), and fails a missing file, a
  source missing from sources.json or a character with fewer than two lines; it WARNs about every line left out. It
  also fails any `consejeros_caracter.problems()`: a character without a trait, an unknown trait, or evidence that is
  not word for word in the same text (the character's fit, or its shown quote) in both languages.
* `expedition_quips()` gives the lines with a place as the Expediciones deck's quips (E313): `{id, advisor, text, lens,
  cells, states, cell, value, source}`, with `advisor` the panel (Hacienda's go to Economy) and the character's name
  before the line.

### suelo.json (lazy, Spain)

Built by `pipeline/build/spain_land.py` (`COUNTRIES = ("es",)`) from `catastro_municipios` (F90) and
`mivau_precio_suelo` (F91). Loaded by the Prosperity advisor's "Suelo" section (`web/js/ext/advisors/views/
prosperityLand.js`) when the advisor opens; a map without the file (the US) never asks for it. It holds only what the
section reads, about 3 kB. The sources' vintages and the MIVAU update date come from sources.json.

```jsonc
{
  "year": 2026,                                   // the Catastro edition; figures as of 31 December of the year before
  "catastro": {
    "nation": {"units", "value" (€), "land_share" (V_SUELO ÷ V_CATASTRAL), "land_m2" (€/m² of urban land)},
    "provinces": {"28": {"land_m2"}, "31": null, …}  // all 52 INE codes; null exactly for the foral provinces
  },
  "mivau": {
    "latest": [2026, 2],                          // the last quarter with a national price
    "provinces": {"20": {"price4", "sales4"}, "51": null, …}  // Ceuta and Melilla null (one shared row, no figure)
  },
  "foral": ["01", "20", "31", "48"]
}
// price4: €/m², the median of the last 4 quarters' prices, null with fewer than 3; sales4: their sales.
```

* The MIVAU price is the Ministry's published estimate, never recomputed from value ÷ area.
* `check` (`spain_land.check`) fails when a lens is missing, `land_value` or `rural_value` is ≤ 0, `ponencia_age` is
  outside 0–60, or a province is null without being foral.
### clasificacion_suelo.json (lazy, Spain)

Built by `pipeline/build/spain_zoning.py` (`COUNTRIES = ("es",)`) from `siu_clases_suelo` (F114), `siane` and
`ine_padron`. Loaded by the Land advisor's "Clasificación del suelo" section (`web/js/ext/advisors/views/landZoning.js`)
when the advisor opens; a map without the file (the US) never asks for it. About 9 kB. Every Text is bilingual.

```jsonc
{
  "version": 1, "vintage": "datos del 26 de noviembre de 2026 (servicio «CLASES_DE_SUELO» descargado el …)",
  "law": Text,                                    // state law, regional classes, the SIU's common names
  "classes": [{"id": "urbano" | "urbanizable" | "no_urbanizable" | "sistemas_generales", "name": Text,
               "description": Text, "color", "share",     // share: Spain's published row (clases_suelo_nac), 0..1
               "short": Text}],                           // optional, the tile label (sistemas_generales)
  "km2": 414420,                                  // classified land of the published row
  "coverage": {"municipalities": 5951, "of": 8132, "population_share", "area_share"},  // Padrón; SIANE km² (EPSG:3035)
  "provinces": {"28": {"shares": {"urbano", "urbanizable", "no_urbanizable", "sistemas_generales"} | null,
                       "municipalities", "of"}, …},       // all 52; shares = Σ km² of a group ÷ Σ km² classified
  "plans": {"figures": {"plan_general", "normas_subsidiarias", "delimitacion", "sin_planeamiento"},
            "decades": {"1960": n, …}, "median_year", "snapshot": "2026-11-18",
            "day": Text,                        // plan_mun, all 8,132 municipalities; day: the snapshot in words
            "mismatch": {"municipalities": 761, "newer": 485, "of": 5951}},  // spain_zoning.plan_mismatch: mapped
                                                // municipalities whose drawn plan is not the one in force
  "updated": {"first": 2010, "median": 2021, "last": 2026}  // years of FechaAct in clases_suelo_mun
}
```

* `check` (`spain_zoning.check`) fails when a lens is missing, a share is outside [0, 1], a `plan_age` is negative or
  from before 1960, the counts do not add up (provinces to the coverage, instruments to the municipalities, decades to
  those with a plan, the mismatch's `of` to the coverage), the mismatch is not `newer` ≤ `municipalities` ≤ `of`, the
  update years are out of order or after the plan list, or a lens's `national` differs from the file's class share.

### acuiferos.json (lazy, Spain)

Built by `pipeline/build/spain_acuiferos.py` (`COUNTRIES = ("es",)`) from `miteco_masas_subterraneas` (F150, F151) and
`_world`. One file for two readers (A136): the `acuiferos` lens's tooltip (`places_from`, which reads `names` and
`labels` only) and the Land advisor's "Agua subterránea" section (`web/js/ext/advisors/views/landAquifers.js`), both
through main.js's cached `loadData`, so one request. A map without the file (the US) never asks for it. About 350 kB,
37 kB gzipped, plus `acuiferos.en.json`. A body carries only what the advisor reads; the chemical confidence and
deadline, the assessment years and the impacts stay in the interim.

```jsonc
{
  "version": 1, "plan": "2022-2027", "updated": "2025-06-15",
  "names": [Text],                  // one tooltip line per body, in `bodies` order:
                                    // «Mancha Occidental I (Guadiana): cuantitativo malo, químico malo»
  "labels": [[int] | null],         // per cell: the bodies that set its category, most km² first (E384); null where
                                    // no body touches the land hex, and on sea
  "districts": {"ES040": Text, …},  // river basin districts; Spanish from the table, English from the WISE CSV
  "bodies": [{"code", "name",       // MITECO's code and name (title-cased; the same in both languages)
              "district",           // a key of `districts`
              "quant": "bueno" | "malo", "chem": "bueno" | "malo",
              "quant_conf",         // confidence of the quantitative assessment: 0 sin información, 1 bajo, 2 medio,
                                    // 3 alto
              "quant_target",       // the plan's deadline for good quantitative status: "2016-2021" (reached),
                                    // "2022-2027", "posterior_2027", "menos_rigurosos" (less stringent objectives,
                                    // already met)
              "km2",                // the body's area measured on the (equal-area) map
              "hexes",              // land hexes where it counts
              "land_hexes"}]        // land hexes it touches at all
}
```

The lens (in lenses.json, group `land`) carries `values` (0 `bueno`, 1 `quimico`, 2 `cuantitativo`, 3 `ambos`: 2 × any
counted body poor in quantity + any poor in chemistry), the four `categories` with their colours and descriptions,
`null_label`, `note` and `description`; `places_from: "acuiferos"`. `check` (`spain_acuiferos.check`, A137) fails
when the lens or its categories are missing, a value is outside 0..3 or off land, `labels` are set where the value is
null or the other way round, a hex's category is not the one its labelled bodies give, a body's `hexes` differ from
the labels, the counts of poor bodies differ from the interim's, fewer than 80 % of land hexes have a value, or a body
touches no land hex and its code is not in `EXPLAINED`.

### radon.json (lazy, Spain)

Written by `spain_radon.lenses()` (`pipeline/build/spain_radon.py`, called by spain.py with its population weights;
`COUNTRIES = ("es",)`) from `csn_radon`, `cte_radon` (F295) and `ine_padron`. Read only by the `radon` lens's tooltip
(`places_from`). A map without the file (the US) never asks for it. About 380 kB, 57 kB gzipped, plus `radon.en.json`.

```jsonc
{
  "version": 1,
  "names": [Text],           // first the share lines that occur, by class and share: «Más de 400 Bq/m³ en el 60 % del
                             // área cartografiada», «… en menos del 10 % …», «… en casi toda …», «… en toda el área
                             // cartografiada»; then the zone lines that occur, by zone and codes: «Zona II del CTE,
                             // actuación prioritaria: Ourense, Amoeiro, Coles», «Zona I del CTE: …» (SIANE's names)
  "labels": [[int] | null]   // per cell, at most 7: the classes on at least 5 % of the hex's mapped area, largest
                             // first, in tens of percent by largest remainder (never over 100 % together); then a
                             // zone II line and a zone I line with every listed municipality that has residents on
                             // the hex, by residents (A386). null where the value is null, and on sea
}
```

The lens (in lenses.json, group `hazards`) carries `values` (0 under 100, 1 101-200, 2 201-300, 3 301-400, 4 over 400
Bq/m³: the class that covers most of the area the CSN maps in the hex, in km² on the map, the higher on a tie), five `categories`
(`hasta_100`, `101_200`, `201_300`, `301_400`, `mas_400`) with their colours (E695) and descriptions, `null_label`
(«Fuera del mapa del CSN»), `note`, `description`, `higher_is: "bad"`, `source: "csn_radon"`, `also_sources:
["cte_radon", "ine_padron"]`, `touch_details` and `places_from: "radon"`. `check` (`spain_radon.check`) fails when the
lens or its categories are missing, a value is outside 0..4 or off land, `labels` are set where the value is null or
the other way round, a value differs from a recomputation from the interims, a hex has over 7 lines or a line no hex
shows, a hex's share lines are not those of its recomputed shares, a zone line names another name or zone than
`siane` and `cte_radon`, a listed municipality with residents is on no hex, fewer than 99 % of land hexes have a
class, a class's km² over the hexes differ from the CSN's areas by over 1 % or its share of the hexes' land by over 2
points, a source of the lens has no vintage in sources.json, or the description does not give the interim's count of
zone II municipalities. It recomputes from the interim `_radon` that the build writes (each class's km² per hex, the
zone and codes of each zone line), so it does not spread the polygons again.

### balnearios.json (lazy, Spain)

Built by `pipeline/build/spain_balnearios.py` (`COUNTRIES = ("es",)`) from `imserso_termalismo` (F172), `siane` and
`_world`. Read only by the `balnearios` lens's tooltip (`places_from`). About 155 kB, 5 kB gzipped (the labels of
every hex), plus `balnearios.en.json`.

```jsonc
{
  "version": 1, "boe": "BOE-A-2026-23163", "published": "2026-11-04",
  "names": [Text],             // one tooltip line per spa, in the annex's order, all from one template (E471, E472):
                               // «Lanjarón: tratamientos 1 (reumatológico) - 3 (digestivo); turno de 10 días 420,31 €
                               // (Hoteles 3*), 322,45 € (Resto hoteles), 454,28 € (Hotel 4*); de abril a octubre,
                               // 23,20 € más»; a spa with stays only from April: «Panticosa: tratamientos 1
                               // (reumatológico) - 5 (dermatológico); turno de 10 días 477,48 €, solo de abril a
                               // octubre; con acercamiento gratuito»
  "labels": [[int] | null],    // per cell: the spas on it, in the annex's order; null where none, and on sea
  "spas": [{"name",            // the annex's base name, title-cased ('LANJARÓN 2 (Hoteles 3*)' → «Lanjarón»), its accent
                               // put back where the capitals drop it (`NAMES`: 'DAVILA' → «Dávila»)
            "locality",        // as the annex writes it
            "municipality",    // SIANE's name of the municipality it is placed in
            "lodgings",        // the annex's lodging labels, as written, for a spa with them
            "cell",            // its hex
            "rows"}]           // indices of its rows in the annex (every row in exactly one spa)
}
```

`check` (`spain_balnearios.check`) fails when the lens or the file is missing, `values`, `labels` and `owner` differ in
length, a land hex's value is not its number of labels, labels lie on sea or are an empty list, the counted spas, the
lines and `spas` differ in number, a spa is not listed on its own hex, or the spas do not cover each of the annex's 87
rows once. spain_hacienda's check counts it among `PARTIAL_PLACES` (a hex with 0 has no line).

The interim `imserso_termalismo.json` (`pipeline/sources/es/imserso_termalismo.py`):

```jsonc
{"vintage": "BOE-A-2026-23163, 4 November 2026", "_files": ["BOE-A-2026-23163.xml"],
 "boe": "BOE-A-2026-23163", "year": 2027, "published": "2026-11-04", "updated": "2026-11-04T07:16:16",
 // year, published, places and imserso_per_place are the source's constants, which process checks against the call
 "places": 199000, "turn_days": 10, "nights": 9, "imserso_per_place": [178.43, 201.63],  // arts. 1.1, 1.3, 2.4
 "treatments": {"1": "Reumatológico", …, "6": "Nervios"},   // the annex's legend
 "rows": [{"community": "ANDALUCÍA", "province": "04", "province_name": "Almería", "locality": "Alhama de Almería",
           "name": "SAN NICOLÁS", "codes": [1, 2], "codes_text": "1-2",
           "prices": [11 floats],     // February to December, € per person and stay
           "scheduled": [11 bools],   // months with stays scheduled (the annex's shaded cells)
           "shuttle": false}]}        // «*»: free shuttle from a nearby town
```
### despensa.json (lazy, Spain)

Built by `pipeline/build/spain_despensa.py` (`COUNTRIES = ("es",)`) from `mapa_panel_hogares` (F165, E441-E444). Read by
the pantry extension (`web/js/ext/despensa`, A164) the first time its panel opens and by the Prosperity advisor's
"Despensa de los hogares" section (`views/prosperityPantry.js`, A165), both through main.js's cached `loadData`. About
11 kB, plus `despensa.en.json` with the food names and units.

```jsonc
{
  "source": "mapa_panel_hogares", "method": "<MAPA's methodology PDF>",
  "years": [2022, 2023, 2024, 2025], "year": 2025,
  "updated": {"2022": "2025-06-09", …},     // each workbook's Last-Modified, which the licence asks to keep
  "default": "pescado",                     // the food of lenses.json (and of the expedition cards)
  "communities": ["01", …, "17"],           // INE codes; no Ceuta (18) or Melilla (19)
  "names": {"01": "Andalucía", …},
  "community_of": {"04": "01", …},          // province → community, for the panel's 50 provinces
  "foods": [{"id": "pescado", "emoji": "🐟", "name": Text, "label": Text, "unit": "kg" | "l" | "u",
             "unit_text": Text,             // the lens's unit line: «kg por persona y año»
             "heading": Text,               // «Despensa · pescado y marisco · 2025»
             "domain": [13, 24],            // floor of the lowest, ceil of the highest community in the latest year (E441)
             "spain": [19.25, 18.92, 17.99, 17.92],             // one per year of `years`
             "values": {"16": [23.35, 24.11, 23.18, 23.89], …}}] // each community's
}
```

The lens `despensa` (in lenses.json, group `food`) shows the default food in the latest year: `values` written once
per province (`values_by: "state"`), each its community's figure, null in Ceuta and Melilla (`null_label`);
`format: "float"`, `decimals: 1`, `scale: "linear"`, `higher_is: "neutral"`, its own `ramp` and `domain` (not the
percentile of `set_domains`), `national` from the panel's Spain column (basis `source`), `units` at the community level,
`note` and `description`, and a block `despensa: {year, latest_published, food, nation, communities}` that `check`
reads. `check` (`spain_despensa.check`) fails when the lens or its block is missing, a hex does not hold its
community's figure, `national` is not Spain's, the block differs from the interim, or `despensa.json` lacks a food, a
community or a year; it adds a NOTE when MAPA's page links a newer year than the map shows.

### un_dia.json (lazy, Spain)

Built by `pipeline/build/spain_un_dia.py` (`COUNTRIES = ("es",)`) from `ine_eet` (F228, F229, E556-E559). Read by
`web/js/ext/unDia` (A256) the first time its panel opens, through main.js's cached `loadData`. About 281 kB, 69 kB
gzipped (`check` budget: 120 kB), plus `un_dia.en.json` with the names.

```jsonc
{
  "version": 1, "wave": "2009-2010",
  "unread_microdata": [],                               // files under INE's /ftp/microdatos/emptiem/ no wave reads
  "announced": {"wave": "2024-2025", "date": "2026-12-16"} | null,  // INE's release calendar, kept once it drops off
  "vintage": Text, "sources": ["ine_eet"],
  "first": "06:00", "step": 10, "slots": 144,           // slot k starts at 06:00 + 10k minutes; slot 51 is 14:30
  "activities": [{"id": "duerme", "codes": ["011"], "label": Text, "doing": Text, "domain": [0, 0.997]}, …],
                                                         // come 021; trabaja 111 121 122 129; tele 821 822 829
  "day_types": ["todos", "lunes-jueves", "viernes-domingo"],
  "default": {"slot": 51, "activity": "come", "day_type": "todos"},   // the view of lenses.json
  "units": {
    "01": {"name": Text, "diaries": 2178, "households": 1054,
           "share":   {"todos": {"duerme": [144 ints], …}, …},   // tenths of a point, 0..1000
           "margin":  {same shape},                                // 95 % × √deff, tenths of a point
           "sample":  {"todos": {"duerme": ".l z…" (144 chars)}, …},  // diaries doing it: z none, l 1-29, . 30+
           "verdict": {"todos": {"duerme": "0+-…" (144 chars)}, …}},  // against the rest of Spain; "0" off "."
    …, "18": {…},                                        // Ceuta and Melilla, one unit as in the survey
    "ES": {…}                                            // Spain, without `verdict`
  },
  "community_of": {"04": "01", …, "51": "18", "52": "18"},           // province → unit
  "lunch": {"ES": {"summer": {"centre": 879.5, "margin": 1.8, "diaries": 9880}, "winter": {…}}, "01": {…}, …},
                                                         // minutes after midnight, local clock
  "meal_window": [720, 1020], "seasons": {"summer": ["2010-04-01", "2010-09-30"], "winter": ["2010-01-01", "2010-03-31"]},
  "design_effect": {"deff": 1.49, "pooled": 1.486, "table": "08005", "cells": 171},
  "validation": {"3.1": 0.0, "7.1a": 0.0,               // largest gap with INE's tables, in points
                 "marks": 910}                          // cells whose few-diaries mark matches INE's minus sign
}
```

The lens `un_dia` (in lenses.json, group `life`) shows the default view: `values` written once per province
(`values_by: "state"`), each its unit's share (0..1); `format: "pct"`, `decimals: 0`, its own `ramp` and the come
activity's `domain`, `national` Spain's share (basis `source`), `touch_details`, `note`, `description`, and a block
`un_dia: {wave, unread_microdata, announced, slot, activity, day_type, units}` that `check` reads. `check`
(`spain_un_dia.check`) fails when the lens or its block is missing, a hex does not hold its unit's figure, the file lacks
a unit, day type or activity of 144 shares within 0..1000 and 144 sample marks, a verdict other than "0" sits on a
cell marked "z" or "l" or with a share of 0 or 1000, Spain's four shares add up to more than 100 % at a slot, Ceuta or
Melilla is not unit 18, the file is over its budget, or (on the country's own map) differs from the interim. It adds a
WARN when INE's page links microdata no wave reads or the announced date of a newer wave has passed, and a NOTE while
that date is still to come.

### aceite.json (lazy, Spain)

Built by `pipeline/build/spain_aceite.py` (`COUNTRIES = ("es",)`) from `simo_aceite`, `aeat_comercio_exterior_territorial`
and `ine_censo_cultivos` (A156, E425-E427, F161). Read only by the Commerce advisor's olive oil section
(`web/js/ext/advisors/views/commerceOlive.js`) and the advisors' voices; the lens `aceite_cadena` carries its own
values and lines. A map without the file (the US) never asks for it. About 15 kB, 3 kB gzipped, plus `aceite.en.json`
(the group names).

```jsonc
{
  "version": 1, "campaign": "2024/25", "simo_updated": "2026-05-07",   // SIMO's closing date
  "exports_window": ["2024-10", "2025-09"], "exports_definitive_through": "2024-12",
  "exports_updated": "2026-01-27",                                     // the newest Last-Modified of the AEAT files
  "units": [{"name": Text,             // a province ("Jaén") or a SIMO group ("Galicia (todas sus provincias)")
             "community": "01", "provinces": ["23"], "grouped": false,
             "mills": 332, "mills_reporting": 325,       // SIMO's «*Nº TOTAL» and «**Nº DATOS» (those that declared)
             "oil_t": 563094.0,                          // tonnes of oil the mills made («PRODUCCIÓN»), not of olives
             "bottlers": 264,                            // the bottlers that report to SIMO, not a census
             "olive_ha": 567640 | null,                  // census 2020, the sum of the unit's comarcas; null if INE hides one
             "exported_t": 88987.8, "exported_eur": 393201235,   // NC 1509 abroad, the sum of the unit's provinces (3 decimals)
             "ratio": 0.158 | null,                      // exported ÷ oil made, 4 decimals; null under 1,000 t made (E425)
             "category": 0..3 | null}],                  // the lens's category (E425)
  "provinces": {"23": {"unit": 5 | null,                // index into units; null: no row in SIMO (no registered mill)
                       "olive_ha": 567640 | null, "exported_t": 88987.8, "exported_eur": 393201235,
                       "category": 0..3 | null,          // all 52 (E425, E426)
                       "category_by": "unit" | "bound" | "group" | "exports"}},
                       // unit: its own SIMO row; bound: in a group, from its own exports with the group's oil as a
                       // ceiling on its own; group: the group's, when that ceiling cannot decide; exports: no SIMO row
  "spain": {"mills", "mills_reporting", "oil_t", "bottlers", "bottlers_large", "operators",   // large bottlers and operators: no province
            "cooperative_t", "industrial_t", "olive_ha", "olive_ha_census_year",
            "exported_t", "exported_eur",               // the AEAT sum, unassigned lines included
            "exported_t_simo",                          // SIMO's campaign balance, for the cross-check
            "unassigned_t", "pomace_exported_t", "exported_by_cn8": {"15092000": t, …}}
}
```

The lens (in lenses.json, group `land`, after `acuiferos`): `format: "category"`, four `categories` (0 `produce`, 1
`parecido`, 2 `vende`, 3 `poco`) with colours and descriptions, `domain [0, 3]`, `values_by: "state"` and
`labels_by: "state"` (one value and one tooltip line per province in world.json's `states` order), `null_label`,
`note`, `description`, `source: "simo_aceite"`, `also_sources` the AEAT and the census, `touch_details`. `check`
(`spain_aceite.check`, A156) fails when a category of the lens or the file is not the one its unit's figures give, a
province's `category_by` is not the basis its figures give, a group's exports are not its provinces' sum, a value is outside
0..3 or the lens breaks the categorical contract; WARN when the AEAT and SIMO export totals differ by more than 3 % or SIMO gives none;
NOTE when the file is missing, and when the AEAT files are newer than the day the months after
`exports_definitive_through` should have turned final (`definitive_due`).

### escasez.json (lazy, Spain)

Built by `pipeline/build/spain_escasez.py` (`COUNTRIES = ("es",)`) from `miteco_escasez` (F159) and `_world`. Read by
the `escasez` lens (`web/js/ext/escasez`, which adds the lens in the browser after `embalses`), the Land advisor's
"Escasez de agua" section (`views/landScarcity.js`), the What's new item `escasez` and the Unciv drought
(`spain_unciv_drought.season`); the browser reads it through the cached `loadData`, so one request. A map without the
file (the US) never asks for it. About 100 kB, plus `escasez.en.json`.

```jsonc
{
  "version": 1,
  "months": ["2019-01", …, "2026-10"],   // every month, no gap
  "plans": ["2018", …, "2026"],          // per month: the drought plans in force (2026 from June 2026)
  "categories": [{"id": "normalidad" | "prealerta" | "alerta" | "emergencia", "name": Text, "color", "description": Text}],
  "null_label": Text, "note": Text, "description": Text,
  "districts": {"ES010": "Miño-Sil", …},
  "units": [{"code": "ES010_06", "names": {"2018": "Limia", "2026": "Limia"}, "district": "ES010",
             // each plan's printed name; a month shows the one of the plan in force, else the other
             "km2", "hexes", "land_hexes",     // km² on the equal-area map; land hexes it paints; land hexes it touches
             "scenario": "0011122333…",        // one char per month: 0-3, "-" without a value; a split unit's is the
                                               // most severe of its parts (E418)
             "index": [433, …, null],          // the status index in thousandths, as printed; null for a text cell
             "parts"?: [{"code": "ES020_0301", "name": "Tuerto", "from": "2026-06", "scenario", "index"}]}],
  "cell_unit": [[start, length, unit], …],     // runs of hex indices painted by one unit: when the units together
                                               // cover half a land hex, the one with most km² in it (E418)
  "land_in_polygons": 5100,                    // land hexes any polygon touches (the coverage check's base)
  "outside": [[start, length], …],             // runs of land hexes no polygon (and no city unit) touches: only
                                               // these name the agency of `excluded` in the tooltip; a null land
                                               // hex not in it is one the polygons cover less than half of
  "excluded": [{"id", "name": Text, "agency": Text | null, "url" | null, "provinces": ["08", …]}],
  "sources": ["miteco_escasez"]
}
```

`check` (`spain_escasez.check`) fails on a scenario outside 0-3, a run off land or of an unknown unit, a split unit
that is not the worst of its parts, a unit's `hexes` that are not its runs, fewer than 80 % of `land_in_polygons` with
a unit, two units overlapping by more than 1 % of the smaller (on a 1 km lattice of the interim's polygons), a unit on
no land hex outside `EXPLAINED`, a hex in `outside` with a unit or off land, a part whose `from` is before the 2026
plans, and any month of `escasez_memoria_totales.csv` whose counts of units in Emergencia and Alerta (as the tables print
them) differ from the memoria's (`miteco_escasez.memoria_totals`; October 2026: 8 and 13). Those counts are the
intercommunity demarcations' only: the memoria's Spain total adds Galicia-Costa and the Basque internal basins (22 in
Alerta in October 2026), so the panel and the advisor say «en las cuencas intercomunitarias».

Interim `miteco_escasez`: `{"months", "plans", "districts", "units": [{"code", "names", "district", "scenario",
"index", "parts"?, "layer_km2" and "rings" (lon/lat) | "province"}], "notes", "vintage"}`. A month takes only the rows
printed on the units of the plan in force (`plan_of`); `notes` lists the months two such reports give differently (the
later report wins: today Sil Inferior and Cabe in June 2025, Prealerta in the June 2026 report against Normalidad in
November 2025's, same index). `process` also fails when the units a memoria names in a scenario
(`escasez_memoria_unidades.csv`) are not the colours' ones, except the known conflicts in `PROSE_CONFLICTS` (November
2026: the prose keeps Irati, Arga y Ega in Emergencia, the table colours Aragón y Arba; the tables win).

### cortes.json (lazy, Spain)

Built by `pipeline/build/spain_cortes.py` (`COUNTRIES = ("es",)`) from `miteco_calidad_zonal` (F242). Read by the
`cortes` lens (`web/js/ext/cortes`, which adds the lens in the browser after `renewables_mw`), the Energy advisor's
"Cortes de luz" section (`views/energyOutages.js`) and the Unciv blackout (`spain_unciv_cortes.season`); the browser
reads it through the cached `loadData`, so one request. A map without the file (the US) never asks for it. About
300 kB, plus `cortes.en.json`.

```jsonc
{
  "version": 1, "source": "miteco_calidad_zonal", "national_basis": "source",
  "years": [2003, …, 2021],
  "mean": {"from": 2017, "to": 2021},          // the pseudo-year "mean": the last MEAN_YEARS (5) years (E584)
  "zones": [{"id": "U" | "S" | "RC" | "RD" | "T", "name": Text, "limit_h"?: 1.5 | 3.5 | 6 | 9,
             "scale_max_min": 90 | 210 | 360 | 540 | 270}],
                                               // RD 1955/2000 art. 99.4 zones; T is the whole province; limit_h, the
                                               // unplanned TIEPI art. 106.3 allows each distributor (none for T);
                                               // scale_max_min, the lens's top: limit_h × 60, for T a convention (E584)
  "causes": [{"id": "programmed" | "own" | "force" | "third" | "transport_generation", "name": Text}],
  "row": ["tiepi_h", "programmed_h", "own_h", "force_h", "third_h", "transport_generation_h", "niepi", "mva", "supplies"],
  "data": {"27": {"T": {"mean": row, "2003": row, …, "2021": row}, "U": {…}, …}, …},
                                               // by INE province code, zone and period; a zone the province lacks is
                                               // absent, a year without rows too (Ceuta 2010); no mean without all
                                               // its years. Hours as GECOS prints them (2 decimals), the mean to 3;
                                               // supplies null where GECOS leaves the cell empty
  "spain": {"T": {"mean": row, …}, …},         // GECOS's national file, never a mean of the provinces
  "offered": [2003, …, 2021],                  // the years GECOS lists: a newer one is a check NOTE
  "description": Text, "note": Text, "vintage": "MITECO (GECOS), 2003-2021"
}
```

The browser shows `round(h × 60)` minutes; the causes in the tooltip are shares of their sum; unplanned hours are
`own + force + third + transport_generation`. `check` (`spain_cortes.check`) fails on a land province without its mean
TOTAL row, a mean that is not the mean of its years, Spain's rows not the national file's, hours outside 0-72, causes
that do not add up to TIEPI within 0.035 h, or a community's yearly MVA pool of its provinces' unplanned or own hours
more than 0.035 h off GECOS's own community figure, and gives a NOTE when GECOS offers a year past the last one.

Interim `miteco_calidad_zonal`: `{"years", "offered", "provinces": {ine: {year: {zone: {"mva", "supplies" | null,
"tiepi": {"p_transport", "p_distribution", "i_generation", "i_transport", "i_third", "i_force", "i_own"},
"tiepi_total", "niepi": {…the same}, "niepi_total"}}}}, "spain": {year: {zone: {…}}}, "communities": {ine community
code: {year: {"T": {…}}}}, "vintage"}`, values in hours or interruptions as printed; `communities` is GECOS's own
aggregate by autonomous community (`Agr=ca`), kept for `spain_cortes.check`. `process` fails on a header that is not the
expected one, a province or community name INE does not use, a community without figures, a missing province-year other than Ceuta 2010 (`EXPLAINED`), causes that do not add up to the index, a
TOTAL row that is not the MVA-weighted mean of its zones (0.01) and a Spain TOTAL that is not the MVA-weighted pool of
the provinces (0.01).

### clima_futuro.json and clima_futuro_<ssp>_<period>.json (lazy, Spain)

Built by `pipeline/build/spain_clima_futuro.py` (`COUNTRIES = ("es",)`) from `adaptecca_cmip6` (Escenarios-PNACC 2024:
11 CMIP6 models downscaled to ROCIO's grid, from the AdapteCCa viewer). Loaded by the climate of the month on the first
pick of a horizon (`clima_futuro.json`, about 1.3 MB) and then one scenario-horizon file per pick (12 files, about
1.4 MB each; `ssp` is `ssp126`, `ssp245`, `ssp370` or `ssp585`, `period` is `near_future`, `medium_future` or
`far_future`).

```jsonc
// clima_futuro.json
{
  "version": 1, "vintage": "Escenarios-PNACC 2024 · visor AdapteCCa v2.0 (2026-11-12)",
  "sources": ["adaptecca_cmip6", "aemet_rocio"], "reference": "1971-2000",
  "horizons": {"near_future": "2011-2040", "medium_future": "2041-2070", "far_future": "2071-2100"},
  "scenarios": ["ssp126", "ssp245", "ssp370", "ssp585"], "models": 11,
  "rules": {"model": Text, "change": Text, "reference": Text, "agreement": Text, "range": Text, "frost": Text,
            "tropical": Text, "dry": Text},                     // quoted by the panel and the Almanac
  "vars": {"temp": {"scale": 10, "change": "abs"}, "tmax": {"scale": 10, "change": "abs"},
           "prec": {"scale": 1000, "change": "rel"},       // rain in mm a day: a dry month has a few thousandths
           "frost": {"scale": 10, "change": "abs"}, "tropical": {"scale": 10, "change": "abs"}},
  "ref": {var: [[int|null per land hex] × 13]},    // the models' 1971-2000 value × scale; index 12 = the year (A467)
  "domains": {"temp": [lo, hi], "prec": [-a, a], "frost": [lo, 0], "tropical": [0, hi]},   // of the change
  "spain": {"ssp245_medium_future": {var: {"change": [13 numbers], "min": n, "max": n}}, …},  // min/max: the year
  "provinces": {"09": {"ssp245_medium_future": {var: {"change": n, "min": n, "max": n}}, …}, …},  // annual, 52 codes
  "control": {"tmean_anom_Jul": {"max_diff": n, "hexes": n, "unit": "°C" | "days" | "pp"}, …}
}
// clima_futuro_ssp245_medium_future.json
{
  "version": 1, "scenario": "ssp245", "period": "medium_future", "years": "2041-2070",
  "change": {var: [[int|null per land hex] × 13]},    // × scale; rain in whole % (scale 1); tmax included
  "range": {var: {"min": [int|null], "max": [int|null]}},  // the 11 models' annual change, the 4 map variables
  "hatch": {var: [base64 × 13]}                        // bit k (byte k // 8, lowest bit first): land hex k
}
```

* A hex takes the points of the model grid the way clima.json takes ROCIO's (`spain_clima.hex_members`).
* `change`: future minus reference of the hex means, both from the same models (never against the observed
  1991-2020); rain is 100 · (future − reference) / reference of the hex's mean rain, null where that reference is under
  0.1 mm a day (`DRY_MM_DAY`, a spainciv convention: 0.63 % of the hex-months, summer in the Canaries and the
  south-east, where the change runs from -100 % to +417 %, the largest from 0.018 to 0.095 mm a day). The interim keeps
  rain with 4 decimals so those months are not rounded to 0.00 or 0.01. The browser gets the models' future value as
  ref + change (rain: ref · (1 + change / 100)) and labels it as the models' value; the tooltip gives rain as the
  month's total in mm (mm a day × the month's days, February 28.25, a convention), the unit of the observed line under it.
* `hatch`: a hex is set when at least half of its points carry AdapteCCa's "no agreement" (fewer than 80 % of the
  models agree on the sign of the change; IPCC AR6 Atlas, simple method).
* `range` and the `min`/`max` of `spain` and `provinces`: each model's annual change computed like the ensemble's, then
  the lowest and highest of the 11.
* `spain` and `provinces`: the mean over their land hexes (they all have the same area); rain as the ratio of the means.
* `domains`: the 0.2nd-99.8th percentile of the hex changes over the 12 combinations and the 12 months, anchored at 0 as
  the variable needs, so every month, scenario and horizon is drawn on one scale.
* `control`: the largest difference over the hexes between spainciv's change and AdapteCCa's own anomaly layer (SSP2-4.5,
  2041-2070, July and the year); `check` fails above 0.05 °C or days and warns above 1 percentage point of rain.
* `rules` are bilingual (`clima_futuro.en.json`); the combination files have no texts, so their `.en.json` are `{}`.

### covid.json (lazy, Spain)

Built by `pipeline/build/spain_covid.py` (`COUNTRIES = ("es",)`) from `isciii_covid` (RENAVE's definitive files, CNE,
ISCIII) and `ine_padron`. Loaded by the COVID-19 lenses (`web/js/ext/covid`) the first time one opens. About 100 kB,
32 kB gzipped. DECISIONS E237-E239, A75, F98.

```jsonc
{
  "source": "isciii_covid", "consolidated": "2023-07-05", "extracted": "2023-11-03",
  "weeks": ["2020-01-06", …, "2023-06-26"],   // 182 Mondays a week apart; a week runs Monday to Sunday
  "cases_until": 115,                         // index of the last week with all-ages cases (2022-03-21)
  "rules": [{"date": "2020-05-11", "label": Text, "text": Text}, {"date": "2022-03-28", "label": Text, "text": Text}],
  "domains": {"cases": [5, 5000], "hosp": [0.2, 200], "deaths": [0.1, 100]},  // per 100,000, log scale
  "pop": {"2020": {"01": n, …, "52": n, "ES": n}, …, "2023": {…}},            // Padrón, 1 January
  "provinces": {"01": {"cases": [int | null × 182], "hosp": [int × 182], "deaths": [int × 182]}, …},  // 52 INE codes
  "unknown": {"cases": […], "hosp": […], "deaths": […]}                         // records with no province (NC)
}
```

* Only counts and denominators are stored. The rate of a week is count ÷ `pop[year of its Monday]` × 100,000, Spain's
  count is Σ provinces + `unknown`, and the 14-day indicator is (week k + week k-1) ÷ population × 100,000, all computed
  once in `ext/covid/series.js`.
* `cases` is null exactly after `cases_until`: from 28 March 2022 only cases aged 60 and over are notified.
* `domains`: [max ÷ 1000, max], max being the highest province-week rate rounded up on a 1-2-5 step.
* `rules` are bilingual (`tr`; the English overlay is `covid.en.json`): the two dated changes the panel draws on its line.
* `check` fails unless there are 182 Mondays a week apart, the 52 provinces, cases null exactly after `cases_until`
  and every measure's sum equal to the interim totals minus the days dropped outside the complete weeks; a missing
  file is a NOTE.
### apellidos.json (lazy, Spain)

`pipeline/build/spain_apellidos.py`; read by the surnames panel (`web/js/ext/apellidos`) when it opens:
`{"vintage": Text, "source": "ine_apellidos", "date": "2025-01-01", "population": 49128297, "spain": {"top10_share":
0.1727, "top": [[surname, count, ‰] × 100]}, "provinces": {"01": {"name": "Araba/Álava", "population": 341961, "top":
[[surname, count, ‰] × 50], "top10_share", "characteristic": {"name", "permille", "ratio"}}, …}}` (52 provinces, about
66 kB). ‰ are of the province's residents (Spain's for `spain.top`), to 2 decimals; a province's `population` is count ÷
‰ of its first row. `characteristic` is the surname of the 50 with the highest ratio of its province ‰ to its Spain ‰
(first-surname count ÷ `population` of Spain), `ratio` to 3 decimals; the tooltip line and the panel round it once,
halves up, from that stored value (`half_up`, as `Intl.NumberFormat` rounds), so both give the same whole number. Names as INE writes them (capitals, no accents);
province names from `provinces.py`. The panel's table column «Lo llevan» is each province's first row's ‰ ÷ 1000, the
share of its residents whose first surname is its most frequent; the line above the table gives Spain's, Σ of the
first rows' counts ÷ Σ of the provinces' `population` (`spainShare` in `model.js`, E321). The overlay holds the vintage
only.

### apellidos_espana.json (lazy, Spain)

Same builder; read by the panel the first time its search field gets focus or a surname is chosen: `{"vintage": Text,
"source": "ine_apellidos", "population": 49128297, "rows": [[surname, first, second | null, both | null]]}`, every
surname borne as first surname by 20 people or more (86,512), in INE's order (by first-surname count); null where INE
writes `..`. INE stores a surname in 25 characters and cuts longer ones (FERNANDEZ DE VILLAVICENCI), so the panel cuts
what is typed to 25 too, for the lookup and the link (`INE_WIDTH`). INE's application also answers for surnames of 5 to
19 people, which this file does not have; the panel says so and links to it. About 2.1 MB, 0.6 MB with gzip.

The interim `ine_apellidos.json` (`pipeline/sources/es/ine_apellidos.py`): `{"date", "population", "provinces": {code:
{"population", "top": [[surname, count, ‰]]}}, "spain_top": [[surname, count, ‰]], "all": [[surname, first, second,
both]]}`, ‰ at INE's full precision.

### nombres_bebes.json (lazy, Spain)

`pipeline/build/spain_nombres.py`; read by the names panel (`web/js/ext/nombres`) when it opens (about 58 kB with
gzip): `{"vintage": Text, "source": "ine_nombres_nacidos", "years": [2000, …, 2025], "status": {"2020": "provisional",
"2021": "provisional", "2025": "definitive", …}, "names": [name, …], "spain": {"2025": {"m": {"total": 165615, "top":
[[i, count] × 100]}, "f": {…}}}, "communities": {"2025": {"09": {"m": {"total": 28019 | null, "top": [[i, count |
null] × 9-12] | null}, "f": {…}}}}, "errata": [{"year", "community", "sex", "what": "total" | "list" | "counts",
"published"}], "community_names": {code: Text}, "community_provinces": {code: [province codes]}, "categories": {"m":
[{"id", "name", "color", "kind": "name" | "tie" | "single", "description"}], "f": […]}, "views": {"2025-m":
{community: category index | null}}}`. `i` indexes `names`. `status` is what the cover says (a year whose cover says
neither, as 2003, has none). A `total` null is a typo of INE's (the boys ÷ girls ratio outside [0.80, 1.25]); a `top`
null is a list INE's file gets wrong; a `count` null is one INE left blank (La Rioja 2010 girls). The overlay holds the
vintage, the community names and the category texts.

### nombres_decadas.json (lazy, Spain)

Same builder and panel (about 83 kB with gzip): `{"vintage": Text, "source": "ine_nombres_decada", "date":
"2025-01-01", "periods": [{"id": "pre1930", "to": 1929}, {"id": "1930", "from": 1930, "to": 1939}, …, {"id": "2020",
"from": 2020, "to": 2024}], each period also with `label`, `when` and `short` (Text: «antes de 1930», «los años setenta»,
«2020-2024»; «antes de 1930», «en los años setenta», «entre 2020 y 2024», the words after «nacidos»; «< 1930», «años 70»,
«2020-24» for the game's table), "names": [name, …], "spain": {"m": {"1970": {"cohort": 3601000, "top": [[i, count, ‰×10]
× 50]}}, "f": {…}}, "provinces": {"08": {"m": {"1970": {"cohort", "top": [[i, count, ‰×10] × 10]}}, "f": {…}}},
"abroad": {"m": {…}, "f": {…}}, "views": {"1970-f": {"heading": Text, "categories": [...], "by_province": {code: category index}}},
"quiz": {"1970-f": [[i, score × 1000] × 15]}}`. ‰ are INE's, of the people of that sex resident on `date` and born in
that place and period, stored as whole tenths; `cohort` is count × 1000 ÷ ‰ of the list's first row, rounded. INE
gives no cohort and prints ‰ with one decimal, so the cohort is approximate (up to about 0.25 % off for a national
period, more for a small province); the panel says «unas N personas» with the formula, and the share born abroad
(abroad cohort ÷ Spain's) comes from the same figures. Ten of the
twenty names INE publishes per province are kept. `quiz` lists the game's fifteen candidates per period and sex,
highest score first (E550): the name's ‰ in the period ÷ its highest ‰ in any other, the fiftieth's ‰ standing in for a
period it is not in, so a lower bound.

The interims (`pipeline/sources/es/ine_nombres.py`): `ine_nombres_nacidos.json` `{"years", "status", "spain": {year:
{sex: {"total", "top": [[name, count]]}}}, "communities": {year: {code: {sex: {"total" | null, "top" | null}}}},
"errata"}` with the ERRATA applied; `ine_nombres_decada.json` `{"date", "periods", "spain": {sex: {period: {"cohort",
"top": [[name, count, ‰]]}}}, "provinces": {code: {sex: {period: …}}}, "abroad": {sex: {period: …}}}` with all twenty.

### avisos.json (lazy, Spain)

`pipeline/build/spain_avisos.py`; read by the warnings lens (`web/js/ext/avisos`) the first time it opens:
`{"version": 1, "sources": ["aemet_avisos"], "vintage": Text, "years": [2018, …, 2026], "partial": {"2018":
["2018-06-18", "2018-12-31"], "2026": ["2026-01-01", "2026-11-29"]}, "default_year": 2025, "phenomena": [{"id":
"lluvias", "name": Text, "codes": [{"code": "PR", "name": Text}]}, …], "coastal_group": "costeros", "zones": [{"code":
"774602", "name", "coastal": bool, "cells": [cell]}], "unplaced": [zone index], "counts": {"todos" | group id: {"YYYY":
[[orange-or-red days, red days] per zone]}}, "spain": {group: {"YYYY": [days with a painted zone in orange or red, in
red]}}, "domain": {group: {"o": [lo, hi], "r": [lo, hi]}}, "top_days": {group: {"o" | "r": {"YYYY": [{"date",
"zones_o", "zones_r", "zones": [zone index at that level]}]}}}, "gaps": [{"from", "to", "hours"}], "note": Text, "rules": {"count", "thresholds", "plan",
"archive", "source", "plan_link": Text, "plan_url"}, "retrieved": "YYYY-MM-DD"}`. A zone-day counts when an orange or red warning was in force
that local day by the latest issuance (E240); a group's days are the union of its phenomena's, `todos` the union of all.
`zones` are sorted by code: land zones (6 digits) have the hexes whose centre they hold (or the nearest within 10 km);
a coastal zone (code + `C`) has the hexes of its land twin that touch a water hex, and only the group `coastal_group`
(the phenomena AEMET issues for sea zones: CO, RI, GA) paints the coastal zones, every other group the land zones
(E242). `top_days` ranks, for each group and level, the dates with most of the zones that group paints. `partial` names the years the archive does not cover
whole; `domain` is the 2nd and 98th percentiles of the complete years pooled (all years when none is complete), its top
raised to the most days of a zone when it would otherwise be 1 (E243). Zone names are AEMET's. The
overlay `avisos.en.json` holds the English vintage, phenomenon names, note and rules. `check(web_dir)` fails when red
exceeds orange-or-red or either exceeds the days of the year, `todos` is below a group, the years are not contiguous or
not those of every count, a land zone has no name, a key tops at 1 day while some zone has more, a zone has days of a phenomenon no group paints,
the `aemet_avisos` interim lacks zone 774602's red rain day on
2024-10-29 (the DANA), or the value of `AEMET_API_KEY` (when set) is in `data/raw/aemet_avisos/*.json` or
`avisos*.json`; NOTEs list the zones without a hex and the archive's gaps.

The interim `aemet_avisos.json` (`pipeline/sources/es/aemet_avisos.py`): `{"first_snapshot", "last_snapshot" (UTC ISO),
"end": "2026-11-29", "snapshots": n, "windows": {"tar": n, "vacia": n}, "gaps": [{"from", "to", "hours"}], "zones":
{code: {"name", "coastal", "polygons": [[[lon, lat], …], …]}}, "phenomena": {code: Spanish name from the CAP files}, "days":
{code: {phenomenon: {"o": [day ordinals], "r": [day ordinals]}}}}`, the ordinals of Python's `date.toordinal()`.

### calor.json (lazy, Spain)

Built by `pipeline/build/spain_calor.py` (`COUNTRIES = ("es",)`) from `isciii_momo` (MoMo, CNE-ISCIII), `aemet_avisos`
and `ine_padron`; read by the lens «Muertes atribuidas al calor» (`web/js/ext/calor`) the first time it opens. About
330 kB, 60 kB gzipped. DECISIONS E704-E706, A394-A396, A400, F298. Held while MoMo's licence is undecided (A400): the build
writes it only with `MOMO_PREVIEW=1`, the file is gitignored, `check` fails on it and `package` refuses a site with it.

```jsonc
{
  "version": 1, "source": "isciii_momo", "sources": ["isciii_momo", "aemet_avisos", "ine_padron"],
  "vintage": Text, "modified": "2026-12-04", "data_until": "2026-12-03", "provisional_from": "2026-11-06",
  "window": ["05-16", "09-30"], "summers": [2015, …, 2026], "starts": [0, 138, …],  // index of each summer's first day
  "dates": ["2015-05-16", …, "2026-09-30"],              // window days only, ascending (the last summer cut at data_until)
  "spain": [x × dates],                                  // MoMo's national row, heat-attributable deaths, 2 decimals
  "provinces": {"01": [x × dates], …},                   // 52 INE codes; a whole number has no ".0"
  "outside": {"2015": x, …},                             // Spain, heat-attributable deaths of that year outside the window
  "pop": {"2015": {"01": n, …, "ES": n}, …}, "pop_year": {"2015": 2015, …, "2026": 2025},  // Padrón of 1 January used
  "domain": [0, 50], "scale": "sqrt",
  "avisos": {"first": "2018-06-18", "last": "2026-11-29", "zones": {"01": 3, …},    // land zones per province (182)
             "provinces": {"01": [[day index, orange-or-red zones, red zones], …]},  // only days with a warning
             "spain": [[day index, o, r], …], "gaps": [["2024-06-15", "2024-06-16"]]},
  "notes": {"model", "estimate", "window", "revisions", "padron", "aemet", "gap", "source": Text},
  "links": {"panel", "csv", "report"}
}
```

* Only counts and denominators are stored. A province's value on day k is the sum of its summer from 16 May to k ÷
  `pop[summer]` × 100,000, computed in `ext/calor/model.js` from running sums made once.
* `provisional_from` is 27 days before `data_until`: MoMo corrects the last 28 days for late registrations.
* `avisos` counts the AEMET land zones with an orange-or-red and a red warning for maximum temperatures (`AT`), by
  `spain_vuelta.zone_province`. Days before `first` or after `last` have no warning state (null, not zero).
* `domain`: [0, the highest province-summer rate rounded up on a 1-2-5 step]; a zero paints the lowest colour.
* `notes` are bilingual (`tr`; the English overlay is `calor.en.json`).
* `check` fails on a bad shape (lengths, the 52 provinces, ascending days inside the window, `starts`), a negative
  value, Σ provinces more than 1.0 from Spain in a summer, AEMET red over orange-or-red, more zones than the province's,
  a warning day outside the window or the archive, or a summer without a Padrón; it WARNs when the summers 2022, 2024 or
  2025 drift more than 1 % from MoMo's reports (4789, 2011, 3832), because MoMo revises; a missing file is a NOTE, and
  a file present while the source is held is a FAIL.

The interim `isciii_momo.json` (`pipeline/sources/es/momo.py`, about 1 MB): `{"data_until": "2026-12-03", "modified":
"2026-12-04" (the file's Last-Modified), "first": "2015-01-01", "provinces": {INE code: [x × days]}, "spain": [x ×
days]}`, every day from `first` to `data_until`, heat-attributable deaths of all sexes and ages as MoMo writes them.

### vuelta.json and vuelta_padron.json (lazy, Spain)

`pipeline/build/spain_vuelta.py` (DECISIONS A138, F152) from `embalses.json`, `avisos.json`, `nation.json`,
`world.json` and the interims `aemet_avisos`, `boletin_hidrologico`, `ine_padron`, `_world` and `siane`; read by «Desde tu última visita» (`web/js/ext/vuelta`)
after the first frame, only when storage works and the visitor has a record (once on a first visit, to write it):

```
{"version": 1,
 "vintages": {"embalses": "2026-11-24", "avisos": "2026-11-29", "padron": 2025},
 "avisos": {"end": "2026-11-29", "days": 366,
            "zones": [{"o": [offset], "r": [offset]} | null],   // avisos.json zone order; null for coastal zones
            "spain": {"o": [offset], "r": [offset]},            // days with any land zone in orange or red, in red
            "gaps": [["YYYY-MM-DD", "YYYY-MM-DD"]]},            // avisos.json gaps that overlap the window, first and last day
 "padron": {"year": 2025, "previous": 2024, "spain": [49114494, 48587813]}}
```

`vintages` are `embalses.json` `vintage`, the last day `avisos.json` counts (the end of its last year in `partial`, or
31 December when that year is whole) and `nation.json` `year`. An offset counts days back from `end` (0 is `end`);
offsets are ascending, within `0..days-1`, and `r ⊆ o`. A zone's days are `spain_avisos.group_days` over every
phenomenon, avisos.json's group `todos`. `vuelta_padron.json` is loaded when a place is set or being chosen, and by
the top bar's search at the first keystroke, which takes each municipality's `cell` and `now` (DECISIONS A460):
`{"year": 2025, "previous": 2024, "now": [residents | null per world.counties], "change": [now minus previous | null],
"states": [[residents, change] | null per world.states], "cell": [hex per world.counties], "zone": [index into
avisos.json zones per world.counties], "basin": [index into embalses.json basins | -1 per world.counties]}` from table
29005 (`states` is the fallback for a municipality without both years). `cell` is the hex holding the municipality's
main town (SIANE's capital point), moved onto the nearest land hex of its province when that hex is sea
(`lenses.centre_cell`, the rule the population lens uses for a municipality smaller than a hex); 4311 of the 8132
municipalities own no hex, and for them it is a neighbour's. `zone` and `basin` come from the same point, not from the
hex, which belongs to a single zone and basin (DECISIONS E390): `zone` is the land zone of the municipality's own
province (`spain_vuelta.zone_province`: digits 3-4 of the AEMET code, an island number on the Balearic and Canary
Islands) whose polygon in the `aemet_avisos` interim holds the point, else the nearest of them; `basin` is the first
Boletín basin ring of the `boletin_hidrologico` interim holding it, else the hex's basin, and -1 for the islands, Ceuta
and Melilla. Neither file has text: the overlays `vuelta.en.json` and `vuelta_padron.en.json` are `{}`, and a
rebuild from the cache gives the same bytes. `check(web_dir)` is a NOTE without the files and fails when a vintage
differs from its file, the zones are not avisos.json's in number, a coastal zone has days, offsets are out of range,
unsorted or red outside orange-or-red, a land zone's days of the end's year differ from avisos.json `counts.todos` for
that year (when the window holds the whole year so far), `spain`'s days of that year differ from avisos.json
`spain.todos`, `gaps` are not avisos.json's in the window, `now`, `change`, `cell`, `zone` or `basin` is not one value per
municipality, a `cell` is not a land hex, a `zone` is not a land zone of the municipality's province, a `basin` is -1
outside the islands, Ceuta and Melilla or set inside them, or Σ `now` differs from `padron.spain[0]` and from `nation.json`'s population.

The browser keeps `<product>.vuelta` = `{"v": 1, "at": "YYYY-MM-DD" (local date), "seen": {"embalses", "avisos",
"padron"}, "home": {"geoid"} | null}` in `localStorage`: dates and a place only, every figure on screen is
computed from the current files (DECISIONS A139).

### huelgas.json (lazy, Spain)

Built by `pipeline/build/spain_huelgas.py` (`COUNTRIES = ("es",)`) from `mites_huelgas` and `ss_afiliados_regimenes`
(F160). Two readers through main.js's cached `loadData`, so one request (A154): the strikes lens and its dock
(`web/js/ext/huelgas`) and the Economy advisor's «Huelgas» section (`web/js/ext/advisors/views/economyStrikes.js`). A
map without the file (the US) never asks for it. About 13 kB, plus `huelgas.en.json` with the English texts.

The values below illustrate the shape; they are not the built file's (its `provisional` is empty while every
December edition is final).

```jsonc
{
  "version": 1, "sources": ["mites_huelgas", "ss_afiliados_regimenes"], "vintage": Text,
  "years": [2019, …, 2026],               // contiguous; each year from its December edition, the last maybe partial
  "partial": {"2026": {"from": "2026-01", "to": "2026-10", "updated": "2026-11-07",  // only the last year can be;
              "previous"?: {"year": 2025, "days": 597325, "employees": int, "rate": float}}},  // Spain in the same
                                          // months of the year before, from HUE-SS-R3's change (E422); its own axis
  "provisional": {"2025": {"updated": "2026-02-05"}},  // complete years whose December edition is not final yet (E422)
  "default_year": 2025,                   // the last complete year
  "provinces": {"01": {"days": [int],     // days not worked due to strikes, one per year
                       "employees": [int], // mean month-end employees over the months covered, rounded for display
                       "rate": [float]},   // days ÷ unrounded mean employees × 1000, 2 decimals (computed only here)
                …},                       // the 52 INE province codes
  "spain": {"days", "employees", "rate"}, // the same for Spain; days = Σ provinces
  "derived": [{"province": "26", "year": 2020, "days": 86, "annual": 85}],  // a blank province row: TOTAL less the
                                          // others; `annual`, the Ministry's annual table, when it has the figure (E422)
  "editions": {"2019": {"file": "hue_SS_12_19.xls", "updated": "2020-03-06"}, …},
  "domain": [3, 350], "scale": "log",     // [p10 to one digit, nice(p98)] of the provinces' rates, complete years
  "notes": {"cotizacion", "excluded", "general", "denominator", "editions", "provisional"?, "partial"?, "derived"?,
            "other_series": Text},        // provisional, partial and derived only when the file has one
  "links": {"stats", "method", "differences", "pxweb": url}
}
```

`check()` fails on: not the 52 provinces; an array whose length is not that of `years`; a negative value; employees
≤ 0; a rate that is not days ÷ employees × 1000 beyond rounding; provinces that do not add up to Spain's days;
non-contiguous years; a partial year that is not the last; a provisional year that is not a complete year of the
file, or that the interim does not make provisional (or the other way round); a rate more than 1e-4 (relative) from
the Ministry's ratio where the interim has one; a `derived` entry not blank in the interim, or a blank one not derived;
an `annual` figure that is not the interim's or is too far from the derived one; a `previous` that is in only one of
the file and the interim, or whose days or rate are not the interim's days ÷ employees × 1000; a file over 40 kB.

Interims. `mites_huelgas.json` = `{"editions": {"YYYY": {"file", "label": str | null, "to": "YYYY-MM", "updated":
"YYYY-MM-DD", "provisional": bool | null, "total": int, "provinces": {code: int}, "blank": [code], "annual"?: {code:
int}, "ratio"?: {code | "ES": float}, "previous"?: {"total": int, "days": int}}}}`; `label` is the link's text on the
index page («Año 2026 (Avance Enero-octubre)»), `provisional` true when it says «Avance» or the sheet's note says
«Datos provisionales», false when the label says neither, null without a label (the builder's date rule then
decides); `provinces` leaves out the blank ones, `annual` the blank one-province community's figure in HUE-SS-R3,
`ratio` the Ministry's «jornadas no trabajadas por cada 1000 afiliados» where the edition publishes it, `previous`
(partial editions) HUE-SS-R3's days so far and those less their change on the same period of the year before.
`ss_afiliados_regimenes.json` = `{"months": ["2019-01", …], "employees": {code | "ES": [int × months]}, "rule": str}`:
all schemes less RETA (no SETA and SETA) and the sea scheme's self-employed, both sexes, on the last day of each month.

### empleo_publico.json (lazy, Spain)

Built by `pipeline/build/spain_empleo_publico.py` (`COUNTRIES = ("es",)`) from `epsap` and `ine_ecp_provincias` (F232,
F233). Two readers through main.js's cached `loadData`, so one request (A264): the public employees lens and its dock
(`web/js/ext/empleoPublico`) and the Economy advisor's «Empleados públicos» section
(`web/js/ext/advisors/views/economyStaff.js`). A map without the file (the US) never asks for it. About 30 kB, plus
`empleo_publico.en.json` with the English texts.

```jsonc
{
  "version": 1, "sources": ["epsap", "ine_ecp_provincias"], "vintage": Text,
  "edition": "2026-01",                          // the bulletin's month
  "updated": {"zip": "2026-07-17", "pdf": "2026-08-26"},  // each file's Last-Modified (the licence's update date)
  "dates": {"general": "2026-01-01", "cataluna_ccaa": "2025-07-01", "universities": "2024-12-31",
            "tgss": "2025-12-15"},              // reference dates of the edition (Anexo I)
  "population": {"date": "2026-01-01", "label": "Definitivo"},  // INE's stage of the divisor
  "groups": ["estado", "comunidad", "local", "universidades"],   // our grouping (E566)
  "functions": {"estado": ["ministerios", "ffaa", "guardia_civil", "policia_nacional", "tribunales"],
                "comunidad": ["sanidad", "docencia", "general", "justicia", "policia"],
                "local": ["ayuntamientos", "diputaciones"], "universidades": ["universidades"]},
  "types": ["carrera", "laboral", "otro"],
  "provinces": {"42": {"pop": 90923,             // residents on population.date
                       "total": 8514,            // people working in the province
                       "rate": 93.6,             // total ÷ pop × 1000, one decimal (computed only here)
                       "groups": {"estado": 1519, "comunidad": 5202, "local": 1793, "universidades": 0},
                       "rates": {"estado": 16.7, "comunidad": 57.2, "local": 19.7, "universidades": 0.0},
                                                 // each group's rate; local null in Ceuta and Melilla (no local tier)
                       "functions": {"ministerios": int, …},   // the 13 functions, flat
                       "types": {"carrera": int, "laboral": int, "otro": int}},
                …},                               // the 52 INE province codes
  "spain": {same shape},                          // the provinces plus the staff abroad over Spain's ECP
  "abroad": 9694,                                 // State staff abroad, in Spain and in no province
  "views": ["todas", "estado", "comunidad", "local"],   // no universities view (E601)
  "domain": {"todas": [46, 110], "estado": [3, 29], "comunidad": [17, 58], "local": [7.7, 24]},  // [p2, p98] rounded
                                                 // out, null rates left out
  "universities_by_province": {"01": 7226, …},    // university staff where the bulletin puts them, after corrections
  "corrections": [{"university": "VALÈNCIA (ESTUDI GENERAL)", "from": "03", "to": "46", "people": 8602}],
                                                 // universities moved off the bulletin's province (epsap.MOVED)
  "share_words": {"estado": Text, …},             // each group's share of Spain as game_copy.share_words says it
  "notes": {"workplace", "universities", "dates", "scope", "local_tgss", "ceuta_melilla", "abroad", "grouping",
            "denominator", "no_judgement": Text},
  "credit": Text,                                 // the citation the licence asks for, with the edition and both days
  "links": {"page", "zip", "pdf", "licence", "ecp": url}
}
```

`check()` fails on: not the 52 provinces; groups that do not add up to the total, functions that do not add up to
their group, or types that do not add up to the total; provinces plus abroad that are not Spain, or provinces' residents
that are not Spain's; Spain not the bulletin's Table 1.6 (`epsap.PUBLISHED`: the local sector, the State and community
sectors together with the universities, and the total); a province's total off its row of Table 1.6 beyond the
corrections, or a correction without its note; a block without the four group rates, or Ceuta or Melilla with a local
rate; a rate off people ÷ residents × 1000 beyond rounding; a negative value; a view's domain with low ≥ high; a note missing in either language; the credit line without the
licence's citation; a file over 40 kB.

Interims. `epsap.json` = `{"edition", "updated": {"zip", "pdf"}, "dates", "published": {"estado", "comunidad",
"local", "total"}, "table_1_6": {code | "EXTRANJERO": int}, "corrections": [...], "sha256": {file: hex}, "links",
"credit", "provinces": {code: {"groups", "functions", "types"}}, "abroad": {same}}`, the provinces after corrections.
`ine_ecp_provincias.json` = `{"date": "2026-01-01", "label": "Definitivo", "provinces": {code: int}, "spain": int,
"url"}`.
### empresas.json (lazy, Spain)

Built by `pipeline/build/spain_empresas.py` (written by spain.py) from `ine_dirce_municipios` (F296), and loaded by the
Economy advisor's «Empresas activas» section (`web/js/ext/advisors/views/economyFirms.js`, A388) after the public
employees, only where the page settings list it (`data`). About 9 kB, plus `empresas.en.json` with the English texts.

```jsonc
{
  "version": 1, "sources": ["ine_dirce_municipios"], "vintage": Text,   // «1 de enero de 2025»
  "first": 2023, "last": 2025,                    // the interim's first (comparable) and last years
  "spain": {"total": [first, last], "groups": {"industria" | "construccion" | "comercio" | "servicios": [first, last]},
            "services": {"informacion" | "financieras" | "inmobiliarias" | "profesionales" | "educacion_sanidad" |
                         "otros": [first, last]}},
  "provinces": {"pp": {"total": [first, last], "groups": {…the four…}}},   // all 52, INE's own rows
  "headline": [Text, …],                          // two or three sentences, one rounded figure each (A128/A129)
  "notes": {"break" | "seat" | "net" | "scope": Text},
  "names": {"groups": {g: Text}, "services": {g: Text}},
  "credit": Text, "links": {"table" | "method" | "ioe" | "licence": url}   // under the section's sources
}
```

* `headline`: Spain's change since `first`, then the group that moved most the same way and the one that moved most the
  other way, if any (`spain_empresas.headline`), each passing `game_copy.web_problems` and `headline_problems`.
* `empresas_lugares.json` (same builder, lazy) is the lens's `places_from` file, rows (A470, `vars.first` and
  `vars.last` the two years) and labels.
* `spain_empresas.check` fails a missing lens or one not `signed_pct`, a domain that is not symmetric, a `national` that is
  not Spain's row, provinces that do not add up to Spain, a headline that breaks the copy rules or a missing note in either
  language, files over `BUDGET` gzipped (`empresas_lugares` 95 kB, `empresas` 4 kB per language); on the country's own map
  it also builds the units again from the interim (none under 100 in the first year, every code with a numeric total in
  both years and 100 or more in the first in an own unit, own units and rests adding up to each province's total in
  both years) and ties `last` to the interim's last year.

Interim. `ine_dirce_municipios.json` = `{"table": 4721, "first_comparable": 2023, "years": [2023, …],
"groups": ["total", "industria", "construccion", "comercio", "servicios"], "service_groups": […the six…], "spain": {group
or service group: [int per year]}, "provinces": {"pp": {the same}}, "municipalities": {"ccccc": {"name", "total" and the
four groups: [int | "s" | null per year]}}, "before": {"year": 2022, "total": Spain's total} | null}`. `"s"` is a secret
cell (`.` in the CSV) and `null` one INE does not publish at that size (`""`); no year before `first_comparable` reaches it
but Spain's total of the year before, which the lens description quotes to show the break.

### sismo.json (lazy, Spain)

Built by `pipeline/build/spain_sismo.py` (`COUNTRIES = ("es",)`) from `_world`, `siane` (municipality names),
`ign_peligrosidad`, `ign_terremotos` and `ine_censo_viviendas` (F236, F237). Read only by `web/js/ext/sismo` the first
time its panel opens; a map without the file (the US) never asks for it. About 26 kB gzipped, plus `sismo.en.json`.

```jsonc
{
  "version": 1, "sources": ["ign_peligrosidad", "ign_terremotos", "ine_censo_viviendas"], "vintage": Text,
  "pga": [int | null],                    // per hex, thousandths of g (E572); null off land or without the four nodes
  "pga_domain": [0, 260], "pga_floor_nodes": 280,   // nodes of the grid at exactly 0.04 g
  "bands": [{"id": "0" | "1900" | …, "from": int | null, "to": int, "name": Text}],   // INE's 11 bands with a year
  "cuts": [1900, 1921, 1941, 1951, 1961, 1971, 1981, 1991, 2001, 2011], "default_cut": 1981,   // E573
  "spain": {"principal": [11 ints], "no_consta": int, "total": int},   // main dwellings; total = Σ principal + no_consta
  "units": [{"code": "30024" | "30r", "name": Text, "province": "30", "principal": [11 ints], "no_consta": int,
             "total": int, "rest_of"?: ["30016", "30024", …], "with"?: [str]}],   // listed municipalities with a hex,
                                          // then the rests with data; `with` names the listed ones a rest keeps
  "unit_of": [int | null],                // per hex, index in units: the municipality that claimed it, its own
                                          // municipality's, else its province's rest (E573)
  "folded": ["08101", …],                 // listed municipalities with no hex, left in their province's rest (FOLDED)
  "provinces": {"30": {"pga": [min, median, max]}},   // thousandths of g over the province's land hexes
  "quakes": [{"id": str, "date": "YYYY-MM-DD", "int": "IX-X", "int_n": 9.5, "mag"?: float, "mag_type"?: "Mw" | "mbLg" | …,
              "mag_est"?: true, "place": str, "cell": int, "province": "03"}],
                                          // intensity VII or more on Spanish land, by date (E574); mag_type is the
                                          // IGN code's label (ign_terremotos.MAG_TYPES), mag_est an estimate of Mw
  "left_out": {"abroad": n, "sea": n}, "rows": 318, "min_intensity": 7, "first_year": 1370,
  "rules": Text, "notes": {"no_index", "pga", "floor", "units", "intensity", "before_1370": Text},
  "links": {"pga", "book", "catalogue", "intensity", "magnitude", "ine_prov", "ine_muni": url}
}
```

`check()` fails on: a grid node outside [0, 0.3] g; a node count more than 1 % from 7047; the PGA recomputed at the
nodes of Lorca, Granada and Madrid not the file's; a land hex without a PGA outside `EXPLAINED` (or fewer than 99 % with
one); `pga_floor_nodes` not the interim's; not 52 provinces and 151 municipalities; a unit or Spain whose bands do not
add up to its total less «No consta», or provinces that do not add up to Spain; a listed municipality with no hex
that is not in `FOLDED`, or one in `FOLDED` that has a hex again; `default_cut` not the half rule's;
earthquakes and `left_out` not adding up to `rows`; Arenas del Rey 1884 (event 1979) not in province 18 or Lorca 2011
(1060340) not in 30; a file over 60 kB gzipped. A negative rest of province fails in `rest_of_provinces`.

Interims. `ign_peligrosidad.json` = `{"nodes": [[lon10, lat10, pga]], "rule": str, "floor_nodes": int}` (lon and lat
in whole tenths of a degree). `ign_terremotos.json` = `{"retrieved": "YYYY-MM-DD", "query": {field: value}, "rows": n,
"events": [{"id", "date", "time", "lat", "lon", "depth", "int", "int_n", "mag", "mag_type", "place"}]}`, `mag_type` the
IGN's code as written (a code `MAG_TYPES` lacks fails).
`ine_censo_viviendas.json` = `{"bands": [{"label", "from", "to"}], "spain": counts, "provinces": {code: counts},
"municipalities": {code5: {"name", …counts}}}` with counts = `{"principal": [11 ints], "no_consta": int, "total": int}`.
`ine_viviendas_consumo.json` (F294) = `{"updated": "YYYY-MM-DD", "reference": "2021-01-01", "consumption_year": 2020,
"kwh_bands": [{"label", "from", "to"}] (11, the last `to` null), "spain": C, "communities": {cc: C}, "provinces": {pp:
C}, "municipalities": {code5: {"name", …C}}, "rest_of_province": {pp: C}}` with C = `{"total", "vacias", "bajo",
"esporadico_251_500", "esporadico_501_750", "kwh": [11 ints], "mediana_kwh"}`. Every C adds up to its total, every
province is its municipalities plus its rest, and the provinces and the communities each add up to Spain.
### patentes.json (lazy, Spain)

Built by `pipeline/build/spain_patentes.py` (`COUNTRIES = ("es",)`) from `oepm_invenciones` and `ine_padron` (F240,
A280). Two readers through main.js's cached `loadData`, so one request: the «Invenciones» lens and its dock
(`web/js/ext/patentes`) and the Knowledge advisor's patent and utility model applications section
(`web/js/ext/advisors/views/knowledgePatents.js`), which only shows `trait` (it recomputes nothing);
`pipeline/build/spain_unciv.py` reads its `trait`. A map without
the file (the US) never asks for it. About 17 kB, plus `patentes.en.json` with the English texts.

```jsonc
{
  "version": 1, "sources": ["oepm_invenciones", "ine_padron"], "vintage": Text,
  "updated": "2026-11-10",                // the newest OEPM edition's Last-Modified (the licence asks for it)
  "years": [2024, 2025],                  // complete years with the Padrón of their 1 January; the map's years
  "default_year": 2025,                   // the last of them
  "measures": ["invenciones", "patentes", "modelos_utilidad"],  // both kinds, then each one
  "domain": {"invenciones": [0, 12], …},  // linear, [0, nice(p98)] of the provinces' rates, complete years pooled
  "provinces": {"01": {"patentes": [int], "modelos_utilidad": [int],  // applications from residents, one per year
                       "residents": [int],  // Padrón on 1 January of the year
                       "rate": {"invenciones" | "patentes" | "modelos_utilidad": [float]}},  // per 100,000, 2 decimals
                …},                       // the 52 INE province codes
  "spain": {…, "non_resident": {"patentes": [int], "modelos_utilidad": [int]}},  // the same for Spain: the 52
                                          // provinces' applications over the nation's residents; the OEPM's «No
                                          // Residentes; No Consta» apart
  "communities": {"01": {"name": Text, …}, …, "19": {…}},  // the same per community (provinces.COMMUNITIES), sums
                                          // of provinces, with the community's name as the interface writes it
  "partial": {"2026": {"to": 10, "provisional": true, "patentes": int, "modelos_utilidad": int,  // Spain, January
              "previous": {"year": 2025, "patentes": int, "modelos_utilidad": int} | null}},  // to `to`; the same
                                          // months of the year before; never a rate (E580)
  "trait": {"years": [2024, 2025], "spain_rate": 7.79, "confidence": 0.95,
            "science": 10,                // the bonus in %, unciv.INVENTION_SCIENCE (the advisor's line quotes it)
            "communities": {"01": {"count", "residents", "rate", "lower", "above": bool}, …,  // the 17 communities
                            "18": {"count", "residents", "rate", "city_state": true}, "19": {…}},  // Ceuta and
                                          // Melilla: pooled rate for the advisor's bars, no trait
            "above": ["10", "13", "14", "15"]},  // the Unciv inventive trait (E581)
  "notes": {"domicile", "route", "kinds", "small", "divisor", "partial"?, "trait": Text},  // "small" counts, from
                                          // the file's years, the provinces at ≤ 5 patent applications and ≤ 10 of
                                          // both kinds a year
  "links": {"patentes", "modelos_utilidad", "report", "reuse": url}
}
```

`check()` fails on: a year that is not a complete year of the interim; not the 52 provinces; an array whose length is
not that of `years`; a negative count or residents ≤ 0; a rate that is not count ÷ residents × 100,000 beyond
rounding; a province that is not the interim's; provinces that do not add up to Spain, or Spain and the non-residents
that do not add up to the OEPM's TOTAL; a community that is not the sum of its provinces; a partial year or its same
months of the year before that are not the interim's; a domain that does not start at 0; a trait that the rule does
not give again from the file's counts (`above`, `spain_rate`, `years`, `science` and each community's count, residents,
rate and lower, within 0.006); a file over 30 kB. It warns when a complete year of the interim is left out (no Padrón
of its 1 January yet), and notes each OEPM cell the interim replaced (`errata`: kind, year, month, published → used).

Interim. `oepm_invenciones.json` = `{"updated": "YYYY-MM-DD", "kinds": {"patentes" | "modelos_utilidad": {"years":
{"YYYY": {"edition": file name in archive/, "provisional": bool, "months": 1-12, "provinces": {code: [int | null] ×
12}, "non_resident": [int | null] × 12, "total": [int | null] × 12, "errata"?: [{"month", "published", "used"}]}}}}, "skipped": ["YYYY (file name)"]}`;
the months after `months` are null; `total` is the OEPM's TOTAL with the one cell `errata` replaces (F240);
`skipped` names the year sheets with no month filled yet (a new year's sheet before January's data).

### mudarte.json (lazy, Spain)

`pipeline/build/spain_mudarte.py`; read by «¿Dónde te mudarías?» (`web/js/ext/mudarte`) the first time it opens:
`{"version": 1, "cities": [cities.json ids, same order], "groups": [{"id", "name": Text}], "criteria": [{"id": [a-z]+,
"group", "name": Text, "more": Text, "less": Text, "dir": "more" | "less" (the default direction), "format": "eur" |
"int" | "float" | "pct" | "duration" | "years", "unit": Text, "unit_one"?: Text, "decimals"?: n, "per"?: Text,
"source", "also_sources"?: [ids], "vintage"?: Text, "rule": Text, and exactly one of "field": a cities.json field |
"lens": a lenses.json lens, read at each area's `cell` | "values": [number | null] × 86; "detail"?: [Text | str | null]
× 86, "null_rank"?: "high", "null_text"?: Text}], "excluded": [Text]}`. `field` and `lens` criteria copy nothing: the
browser reads `app.data.cities` and the lens's values, and a `field` criterion's vintage is `nation.json`
`field_vintages[field]` (the Padrón's `vintage` for `population`). "more" and "less" are the phrases for higher and
lower values. With `null_rank: "high"` (the train) a null counts above every value, all nulls tied, and `null_text`
says so on screen. Spain's file has no `lens` criterion: the climate and the sun are `values`, footprint means
weighted by the `developed` lens. `excluded` lists what the panel leaves out and why, with counts worked out from
aire.json, lenses.json, clima.json and the bars of OpenStreetMap (E250). The overlay `mudarte.en.json` holds the English texts. `check(web_dir)` fails when
the ids differ from cities.json, a criterion has not exactly one of field/lens/values or names one that does not exist,
a `values` or `detail` list is not 86 long, a value is not a finite number, an id, group, format, `dir` or `null_rank`
is invalid, a source is not in sources.json, or a criterion lacks a value for some area (`MIN_COVERED`, A159: the train
for fewer than 70, commerce for fewer than 82); a missing file is a NOTE. The criterion `comercio` (E432) is Σ the
Catastro's commercial properties ÷ Σ its residential, commercial and industrial ones over the area's members (the
classes of rci.json), null with `null_text` «Catastro foral, sin dato» for the four areas whose members are all foral; the build fails when
a common-regime member has no Catastro record.
### tuberias.json (lazy, Spain)

`pipeline/build/spain_tuberias.py`; read by the pipelines switch (`web/js/ext/tuberias`) the first time it turns on:
`{"version": 1, "vintage": {"pipes": "OpenStreetMap, 2026-12-01", "capacity": "ENTSOG TP 01-12-2026
https://transparency.entsog.eu/", "terminals": "Wikidata, 2026-12-01"}, "sources": ["osm_tuberias", "entsog_capacidad",
"wikidata_gnl"], "rules": {"pipes", "capacity", "coverage": Text}, "kinds": ["gas", "oil"], "lines": [{"name": str|null,
"operator": str|null, "diameter": str|null, "pressure_bar": num|null, "transmission": bool}], "links": [[a, b, kind,
line|null, sea]], "terminals": [{"id": "LNG-00018", "name": Text, "wikidata": "Q30972283", "cell", "x", "y", "gwh_d":
num|null, "since", "until": "YYYY-MM-DD"|null}], "interconnections": [{"id": "ITP-00033", "name": Text, "place": "Irún", "osm":
way id, "vip": {"id": "ITP-00304", "name": "VIP Pirineos", "with": [ITP ids]}|null, "cell", "x", "y", "entry_gwh_d",
"exit_gwh_d": num|null, "entry_since", "exit_since", "entry_until", "exit_until": "YYYY-MM-DD"|null}], "coverage": {"gas_land_km", "gas_sea_km",
"oil_land_km", "oil_sea_km", "oil_exolum_land_km", "gas_transmission_land_km", "oil_transmission_land_km",
"terminals_reached", "interconnections_reached", "reference": [{"what": Text, "km", "source": Text, "url"}]}}`.

A link is two neighbouring cells `a < b`, `kind` 0 gas or 1 oil (an index into `kinds`), the index of its line in
`lines` (null when the ways on it carry no name, operator, diameter, pressure or usage) and `sea` 1 when only
underwater ways run on it. No link has an end on foreign land; one with both ends at sea is always `sea` 1 (E303).
`lines` keep the OSM tags as mapped: the diameter as written (`26"` is inches, a bare number mm; a bare number under
25 is dropped as no pipeline's millimetres) and the pressure in bar. Terminals sit at their Wikidata position, connections at the first vertex on Spanish land of their cited OSM way;
`x`, `y` are the true position and `cell` its hex. Capacities are ENTSOG's firm technical capacity in GWh a day (kWh/d
÷ 10⁶, one decimal) with the date it applies from and, for a value with an end (ENTSOG's `periodTo` before 2050), the
last gas day it applies to (`until`; null when open-ended); a connection with `vip` carries the virtual point's capacity, which
ENTSOG does not split among its points (F125). `coverage` lengths are km of the simplified lines by the hex of each
segment's midpoint (E304). The overlay `tuberias.en.json` holds the English names, rules and reference texts. The switch's note shows `rules`
and the `reference` documents with their links; the pipe tooltip cites the reference of its kind on land.
`check(web_dir)` fails on a link that is out of range, not between neighbours, with a foreign end, at sea without
`sea`, with an unknown kind or line, or repeated, and on a site off Spanish land; it warns when a terminal or connection
has no OSM gas link within one hex or no capacity, and notes the lengths against the published totals.

The interims (`pipeline/sources/es/tuberias.py`): `osm_tuberias.json` `{"tags": [...], "ways": [{"osm", "kind": "gas" |
"oil", "tags": {substance, name, operator, usage, diameter, pressure, location}, "line": [[lon, lat], …]}]}`;
`entsog_capacidad.json` `{"day", "operator": "ES-TSO-0006", "rows": [{"point", "label", "direction": "entry" | "exit",
"gwh_d", "since", "until"}]}` (LNG-* and ITP-* points only); `wikidata_gnl.json` `{"terminals": [{"qid", "lon", "lat"}]}`.
### canadas.json (lazy, Spain)

`pipeline/build/spain_canadas.py`; read by the drove roads lens and the royal drove roads switch (`web/js/ext/canadas`)
the first time either opens: `{"version": 1, "source": "miteco_vias_pecuarias", "vintage": "2024-12-05", "attribution":
str, "rd": {"title": Text, "url", "date"}, "rules": {"layer", "gaps", "bands": Text}, "lens": {"id": "vias_pecuarias",
"source", "higher_is": "neutral", "description", "note": Text, "values": [km|null per hex], "national": km, "national_basis":
"hexes_covered", "domain":
[lo, hi], "outside": [province codes], "by_type": [[cañada, cordel, vereda, colada and other roads] × 10 per hex |
null], "name_idx": [index into names | null per hex]}, "names": [str], "itineraries": [{"id": 1-15, "name": Text|str,
"great": bool, "rd_km", "layer_km"}], "links": [[a, b, itinerary, name index | null]], "totals": {"km", "km_dedup",
"km_places", "by_community": {code: km}, "by_type": {"CA", "COR", "VE", "CO", "OV", "LA": km}}}`.

`values` are km of road in the hex, one decimal: the associated places (type LA) are left out, and a road drawn twice
side by side counts once (E461). A hex of a covered province with no road has 0; a hex of a province in `outside` (the
layer holds less than 7 km of road per land hex of it) and every hex off Spanish land have null. `by_type` adds up to
the value ×10. `names` are the local names as the layer writes them, in title case where it writes capitals; the
source's QA placeholders («REVISAR - …») are no name. `itineraries` are the fifteen of Real Decreto 925/2026, Anexo I,
named as the decree names them, with its approximate km (`rd_km`) and the km the layer tags with that itinerary,
deduplicated among its own pieces (`layer_km`); 1-11 are the cañadas reales (`great`), 12-15 groups. A link is two
neighbouring cells `a < b` with no end on foreign land, the itinerary with most length on it and its longest local
name, null when none of its pieces there has one (E462). `totals.km` is the whole layer, `km_dedup` what the lens
counts and `km_places` the associated places left out. The overlay `canadas.en.json` holds the English of the texts and
of the groups' names. `check(web_dir)` fails on a null that does not match land and the provinces in `outside`, parts
that do not add up, a bad link or index, itineraries that are not the decree's, `RD_KM` against the decree's total, and
over 100 kB gzipped with the overlay (A174); it warns when an itinerary is drawn longer than 1.5 times its decree
length. `spain_expediciones` gives no card for a scope that holds a province in `outside` (E464).

The interim (`pipeline/sources/es/vias_pecuarias.py`, F170): `miteco_vias_pecuarias.json` `{"layer_date", "updated",
"attribution", "totals": {"km", "by_community", "by_type", "by_itinerary"}, "roads": [{"id", "name", "type", "itinerary":
1-15|null, "sub": 10-13|null, "province", "community", "m", "line": [[[lon, lat], …]]}]}`; `m` is the true length of the
full geometry in metres, `line` the parts simplified to 10 m.
### tren_historia.json (lazy, Spain)

### calzadas.json (lazy, Spain)

`pipeline/build/spain_calzadas.py`; read by the Roman roads switch (`web/js/ext/calzadas`) the first time it turns on:

```
{"version": 1, "source": "itinere_hispania", "vintage": "2024-12-01", "doi": "10.5281/zenodo.14254118",
 "licence": "CC BY 4.0", "attribution": str, "osm_vintage": str,          // osm_carreteras's vintage
 "rules": {"note", "certainty", "follow", "caveat": Text},                // English in calzadas.en.json
 "segments": [{"name": str, "type": "main"|"secondary", "cert": "certain"|"conjectured"|"hypothetical",
               "bib": str|null, "km": its km on Spanish land (1 dec), "follow": {"ref": "A-2", "km"}|null}],
 "links": [[a, b, segment index]],
 "totals": {"km", "km_main", "km_secondary", "km_certain", "km_conjectured", "km_hypothetical", "km_removed",
            "km_outside", "segments", "segments_followed", "segments_hidden", "km_hidden", "km_followed",
            "km_followed_main",
            "follow": {"km": 1, "cos": 0.9, "run_km": 5}}}
```

`segments` are the atlas's records that have a link, in the file's order; `name` is the record's name as Itiner-e
writes it, most often its two end places («Caesaraugusta – Segontia»; 13 of them name one place), `bib` its reference (null
when empty or just "Adapted from"). A segment's `km` counts its steps of 250 m whose midpoint is on a Spanish land hex,
scaled to the length on the ellipsoid; the totals count roads drawn twice once (main roads first; `km_removed`), and
`km_outside` is what falls in Portugal, France or the sea. `segments_hidden` / `km_hidden` are the records with counted
km whose every link went to another segment. `follow` is the motorway with the most km along the segment (every run of
one ref FOLLOW_RUN_KM or longer) under the rule of E672 (`totals.follow` holds its three
thresholds). A link is two neighbouring cells `a < b` with no end on foreign land and the segment of the highest class
on it, then the most length, then the first in the file (E671). `check(web_dir)` fails on an empty network, a bad link
or segment index, a type or certainty outside its set and over 60 kB gzipped with the overlay (A361); it warns when an
autovía runs along more than 30 % of the km or less than 90 % of them are conjectured (the note says nearly all).

The interim (`pipeline/sources/es/itinere_hispania.py`, F287): `itinere_hispania.json` `{"doi", "attribution", "roads":
[{"name", "type", "cert", "bib", "km", "line": [[[lon, lat], …]]}]}`, vintage `2024-12-01`; `km` is measured on the
ellipsoid from the geometry (`Shape_Leng` is 0 on three records), `line` the parts at 5 decimals.

`pipeline/build/spain_tren_historia.py`; read by the railway history lenses (`web/js/ext/railHistory`) the first time
their panel opens: `{"version": 1, "vintage": Text, "sources": ["ferrocarril_historico"], "span": {"from": 1848, "to":
2023}, "rule": "end_of_year", "classes": ["hsr", "iberian", "narrow"], "lines": [Text | string | null], "sections":
[[line, section, class, open, close, reopen, km×10, [a, b, a, b, …], [cell, …]]], "stations": [[name, line, x, y, cell,
class, open, close, reopen]], "outside": [cell, …], "left_out": {"stations_no_year", "stations_no_coords",
"stations_bad_years", "stations_off_map", "no_section", "inconsistent", "sections_stub"}, "corrections": [{"name",
"class", "station", "field", "from", "to", "source"}]}`. `line` indexes `lines` (null for a blank LINE); `section` is the SECTION name (a Text for
the data's English ones, null when blank); `class` indexes `classes`; `close` and `reopen` are 0 when there is none.
A section row groups the records of one class, LINE_CODE, LINE, SECTION and years; `km×10` is its length on the
ellipsoid in tenths of a km (0 for a stub under 50 m, counted in `sections_stub`); its links are hex pairs a < b between
neighbours (`infrastructure.line_links`, no foreign end); its cells, sorted and never empty, are the land ends of its
links, or with none the land hexes its samples fall in, or with none either the nearest land hex to each sample
(`hexes_of`). `outside` lists the land hexes of Las Palmas, Santa Cruz de Tenerife, Ceuta and Melilla, which the
dataset does not cover. A correction's `name` is our label of the corrected record and `field` is "open", "close" or
"reopen". Rows are sorted by opening year. A station's `x`, `y` are world km and
`cell` its nearest land hex. Nothing is computed per year in Python: the year rule ("open at the end of Y when
open ≤ Y and (no closure, or closure > Y, or reopening ≤ Y)"), the km per year, the hex categories and the arrival year
live in `web/js/ext/railHistory/model.js` (E266). `no_section` and `inconsistent` count stations that are kept;
the others count stations left out (E267). The overlay `tren_historia.en.json` holds the English vintage and the
eight LINE and SECTION names the data writes in English. `check(web_dir)` fails on a line or class index out of range,
years out of order or outside the span, a negative km, a link that is not an ordered pair of neighbours, a section
with no cell, a cell off land or a land link end missing from its cells, an `outside` cell off land, or a station off
land.

The interim `ferrocarril_historico.json` (`pipeline/sources/es/ferrocarril_historico.py`): `{"attribution", "classes",
"lines": [{"cls", "f_id", "open", "close", "reopen", "line", "code", "section", "km", "parts": [[[lon, lat], …]]}],
"stations": [{"cls", "name", "open", "close", "reopen", "line", "code", "section", "lonlat": [lon, lat]}], "left_out":
{"stations_no_year", "stations_no_coords", "stations_bad_years"}, "corrections": [{"cls", "f_id", "line", "section",
"station", "field", "from", "to", "name", "source", "note"}]}`, years corrected and the lines simplified to 50 m after their km
was measured.
### edificado.json (lazy, Spain)

`pipeline/build/spain_edificado.py` (`COUNTRIES = ("es",)`); read by «Edificado en…» and «Año en que se llegó a la
mitad de lo edificado hoy» (`web/js/ext/edificado`) the first time their panel opens; a map without the file (the US)
never installs the extension. The overlay `edificado.en.json` holds the English vintage.

```jsonc
{
  "version": 1, "from": 1900, "to": 2025, "unit_m2": 100, "coverage": 0.9,   // to: the last whole year of every source
  "cells": [[cell, n_dated, c0, d1, …, dN], …],   // c0: footprint dated `from` or earlier; dk = round(cum[from+k]) - round(cum[from+k-1]), in units of 100 m²; trailing zeros dropped
  "no_data": [cell, …],                           // land hexes with less than `coverage` of their footprint dated, outside Gipuzkoa
  "partial": {"cell": 0.62, …},                   // hexes with a county sample in Gipuzkoa kept under `coverage`: their dated share (E711)
  "town": {"cell": county, …},                    // each row's municipality with most dated footprint: an index into world.json's counties
  "national": {"res": [ha × (to-from+1)], "other": […], "n": [buildings × …]},   // added each year over `cells`; index 0 = `from` or earlier
  "share_dated": 0.9998,                          // dated footprint over all footprint, every hex
  "heaping": {"round": x, "even": 0.0847},        // share of the footprint dated 1901–1959 on 1910/20/30/40/50, and 5/59
  "left_out": {"no_year", "bad_year", "ruin", "no_geometry", "not_a_building", "after_end", "off_map"},   // buildings
  "census": {"spain": [ours, censo], "provinces": {"28": [ours, censo], …}}, // dwellings before 1981: buildings vs Censo 2021
  "sources": [{"id": "catastro_inspire", "updated": "2026-08-21"}, …],
  "vintage": Text
}
```

A land hex in neither `cells` nor `no_data` has nothing built. Any prefix sum of a row is the rounded cumulative, so
the browser never accumulates rounding. Nothing is computed per year in Python: the cumulative at a year, the year half
of a hex's footprint stood (`MIN_DATED` = 20 dated buildings), the most added in a year or decade and Spain's share
live in `web/js/ext/edificado/model.js` (A377). `check(web_dir)` fails on a row off land, with a negative delta or
longer than the span, a hex listed twice or both kept and `no_data`, a `town` for a hex without a row, national series
of the wrong length, a file over 3 MB, or Spain's share of dwellings before 1981 more than 3 points from the Censo
2021's.

The four interims (`catastro_inspire`, `navarra_edificios`, `bizkaia_edificios`, `araba_edificios`;
`pipeline/sources/es/inspire_bu.py`): `{"cells": {"i,j": [year, res_m2, other_m2, buildings, …]}, "left_out":
{"no_year", "bad_year", "ruin", "no_geometry", "not_a_building"}, "dwellings": {province: [before 1981, dated]},
"buildings", "updated", "files"}`. The key is the 0.002° lattice cell (floor of lon and lat over 0.002); year 0 is
undated; years before 1900 are 1900 (A376); what is not a building is counted, not summed (E710).

### batallas.json (lazy, Spain)

`pipeline/build/spain_batallas.py`; read by the battles lens (`web/js/ext/batallas`) the first time it opens, and by
the daily game: `{"version": 1, "sources": ["wikidata_batallas"], "vintage": Text, "retrieved": "YYYY-MM-DD", "kinds":
[{"id": "battle" | "siege" | "naval", "name": Text}], "conflicts": [{"qid", "name": Text | str}], "battles": [{"qid",
"name": Text | str, "kind": index in kinds, "cell", "place": str (the SIANE municipality) | Text («frente a la costa de
X»), "sea"?: true, "years": [from, to] (astronomical, both included), "date": Text, "approx"?: true, "parts": [index in
conflicts], "legendary"?: true, "wiki": Text | str (the Wikipedia article in each language, else the Wikidata item),
"sitelinks"}], "domain": [1, most battles of any hex over all time], "range": [first year, last year], "default":
{"anio": first year of the busiest decade, "paso": 10}, "left_out": {"abroad", "gibraltar", "sea_far", "area",
"spread", "no_coordinates", "excluded", "no_date", "inconsistent"}, "rules": Text, "note": Text}`. Battles are sorted by
their first day (year, month, day as far as the precision goes), then by sitelinks (most first). A name with a label on one side only is a plain string, the same in both
languages; names and wars are Wikidata's labels with the first letter capitalised. A window is a decade or a century
counted like `spain_personajes.span()` (1800–1809; the 19th century is 1801–1900; with no year 0, 9–1 BC is [-8, 0]
and AD 1–9 is [1, 9]), and a battle counts in every window
it overlaps (E272). The overlay `batallas.en.json` holds the English names, dates, places, kinds, rules and note.
`check(web_dir)` fails when a battle is off Spanish land, `years` is not two whole years in order, the battles and
`left_out` do not add up to the interim's `candidates`, Las Navas de Tolosa (Q219697) is not «16 de julio de 1212»
(the anchor of the calendar inversion) or Bailén (Q1364346) is not on a hex of Bailén; NOTEs give the left-out counts,
the legendary battles, the battles dated to the day before 1582 in the Gregorian calendar model, and the `EXCLUDE`
entries whose Wikidata points no longer fall in Spain.

The interim `wikidata_batallas.json` (`pipeline/sources/es/batallas.py`): `{"retrieved", "candidates": n, "excluded":
{qid: reason}, "items": [{"qid", "label_es" | null (es, mul, ca, gl, eu), "label_en" | null (en, mul), "kind": "battle" |
"siege" | "naval" | null, "legendary": bool, "points": [[lon, lat]], "locations": [{"qid", "point": [lon, lat] | null,
"area": bool (a country, a region, a river, a strait or a mountain range: no battlefield point)}] (only for an item
without points), "in": [qid] (every location, P276, of the item), "dates": {"when" | "start" | "end": [{"year" (astronomical), "month",
"day", "precision", "calendar": "julian" | "gregorian", "rank"}]}, "parts": [{"qid", "es", "en"}], "sitelinks", "wiki":
{"es": title | null, "en": title | null}, "deaths": bool (a P1120 statement)}]}`; vintage `Wikidata, YYYY-MM-DD`.
### titulos.json (lazy, Spain)

`pipeline/build/spain_titulos.py`; read by the noble titles lenses (`web/js/ext/titulos`) the first time one of them or
their panel opens: `{"version": 1, "sources": ["boe_titulos"], "vintage": Text, "retrieved": "YYYY-MM-DD", "window":
{"from": "1960-09-01", "to": "YYYY-MM-DD" (the last summary with a BOE)}, "ranks": [{"id": "principe" | "duque" |
"condeduque" | "marques" | "conde" | "vizconde" | "baron" | "senor", "name": Text («Marquesado» / "Marquessate")}],
"titles": [{"rank": index in ranks, "place": str (as the latest carta that is no misprint writes it, «del X» read «el
X»), "name": Text («Marquesado de Ariza» / "Marquessate of Ariza"), "slug" (of the Spanish name, the `titulo=` key of
the URL), "muni": INE code, "municipality": str (its name in reading order), "cell" (the hex of its capital), "cartas":
[["YYYY-MM-DD" (the day the BOE published the order, not the order's own date), "BOE-A-…", "sucesion" | "cesion" |
"distribucion" | "sentencia"]] (date order)}], "per_year": {"1960": n, …} (cartas of every title, placed or not, by
year of publication; the first and last years are partial), "totals": {"orders", "parsed", "overrides", "cartas",
"titles", "placed", "ambiguous", "no_place", "suppressed", "corrections", "solicitudes", "rehabilitations" (orders and
notices), "cancellations", "dignities", "other"}, "ambiguous": [{"name": Text, "munis": [INE code]}], "suppressed":
[{"name": Text}], "law": "BOE-A-2022-17099", "interval": {"median", "q1", "q3" (years, one decimal; null under four
gaps), "n", "titles" (how many titles give a gap)}, "citation": Text}`. Titles are sorted by number of cartas (most
first), then by the latest carta (newest first), then by slug. A title is its rank and its place folded without
article, spaces or hyphens, with `TYPOS` and `DISTINCT` (E561); the gaps of `interval` are those between two cartas of
a title more than 60 days apart, less those that end in a carta by court ruling or within a year of an order that
cancelled a carta of the title (E564). No field holds a person (A261). The overlay `titulos.en.json` holds the English
names, ranks, vintage and citation. `check(web_dir)` fails when a string of the file or the overlay looks like a
person (`boe_titulos.NAMES`), the totals are under the first run's floors or do not add up, a title is off Spanish
land, two titles of one rank share a municipality (bar a `DISTINCT` pair), a title whose place has an article sits on
a municipality without it, BOE-A-2026-28 is not read as the Condado de las Lagunas or that title is on the map, or
Cheste is not on the hex of Cheste.

The interim `boe_titulos.json` (`pipeline/sources/es/boe_titulos.py`): `{"retrieved": "YYYY-MM-DD", "window": {"from",
"to"}, "cartas": [{"fecha": "YYYY-MM-DD" (publication in the BOE), "id": "BOE-A-…", "rank" (masculine id), "place",
"kind"}], "cancellations": [{"fecha", "id", "rank", "place"}] (the orders that only cancel a carta or a rehabilitation,
when they name a title), "totals": {"orders", "parsed", "overrides"}, "left_out": {"cancel", "correction",
"rehabilitation", "solicitud", "dignidad", "other"}, "suppressed": [[rank, place]] (the 31 titles of art. 41.1 of Ley
20/2022)}`; vintage `BOE daily summaries, 1 September 1960 – D Month YYYY`. No name: the raw extract (`sumarios/AAAA.json`, the items whose title matches
`BROAD`, verbatim) is the only place one is kept.
### silos.json (lazy, Spain)

`pipeline/build/spain_silos.py`; read by the wheat silos lens (`web/js/ext/silos`) the first time it opens, by the land
advisor's section (`web/js/ext/advisors/views/landSilos.js`) and by the daily game, all through `app.loadData`:
`{"version": 1, "sources": ["wikidata_silos", "fega_silos"], "retrieved": "YYYY-MM-DD", "vintage": Text, "years":
[1940, 1989] (the slider: the first and last year of a unit), "kinds": [{"id": "s" | "g" | "z", "name": Text}], "wikidata": {"items", "silos" (with the
castles), "castles", "graneros", "dated", "located", "demolished", "wiki", "area", "outside_years"}, "fega": {"silos",
"graneros", "tonnes", "from", "to", "red_basica", "sale_from", "page_units", "updated": "YYYY-MM-DD", "url", "legal",
"retrieved", "owned": {"as_of": "YYYY-MM", "units", "silos", "tonnes", "url", "rows": [{"locality" (SIANE's municipality name, or
FEGA's in title case), "province" (its name), "silos", "tonnes": [t per silo], "qids": [the units on the map it names]}]},
"sold": {"rows" (dated sales), "printed" (the count under FEGA's table, which does not say what it counts),
"by_year": {"YYYY": n}, "url"}}, "units": {"qid": [...], "name": [...], "kind": [...], "type": [SENPA code |
null], "year": [...], "cell": [...], "area": [m² | null], "demolished": [bool], "wiki": [eswiki title | null], "fega":
[null | {"s": "owned", "t": the row's tonnes, "n": its silos} | {"s": "sold", "y": [deed years], "g"?: units a sale's row names, when more than one}]}, "by_year":
{"silos" | "graneros": {"YYYY": n}}, "by_province": {INE code of the SIANE municipality holding the point (the hex owner's where none does): n}, "left_out": {"no_coordinates", "no_year",
"other_class", "outside"}, "domain_max": most units of a hex, "links": {"typology", "barciela", "wiki": "…/{}"},
"rules": Text, "counts": Text, "owned_gap": Text, "no_capacity": Text, "privacy": Text}`. The units are columnar and in
year order (then QID), so the units in service by a year are a prefix of them; a unit's name is Wikidata's Spanish
label in both languages, its first letter capitalised. No buyer, price or tonnes per sold unit reach the file. The
overlay `silos.en.json` holds the English kinds and texts. `check(web_dir)` fails when a column has another length, a
unit is off Spanish land, of no kind or outside `years`, `by_year` or `by_province` do not add up to the units,
`domain_max` is not the most of any hex, the owned rows do not add up to FEGA's tonnes, the sales by year do not add
up to `sold.rows` or `sold.printed` is not between 1 and them, a buyer or price key appears,
the units and `left_out` do not add up to the interim's items, the silo of Córdoba (Q19950632) is not on a hex of
Córdoba in 1950 or Aliud's (Q99938175) is not FEGA's 30,000 t; NOTEs give the left-out counts and FEGA's 21 units
against its table's 18.

### The `_torres` interim (Spain)

`pipeline/build/spain_torres.py`, from the interim `wikidata_torres.json` (`pipeline/sources/es/torres.py`:
`{"retrieved", "towers": [{"qid", "name" (a label with wiki markup gives way to another language's, F246), "points":
[[lon, lat]], "bic": bool, "municipality" (a municipality of Spain first, then the lowest QID), "wiki"}], "sacks":
[{"qid", "name", "en" | null (English label), "year" | null, "points": [[lon, lat]] (its own, else its places'),
"participants": [qid]}], "blank_points": n}`, vintage `Wikidata, YYYY-MM-DD`). `_torres.json`: `{"towers": [{"qid", "name", "lon", "lat",
"coast_km" (1 decimal), "cell" | null (no land hex), "community" (INE code), "municipality", "bic", "wiki"}], "sacks":
[{"qid", "name", "name_en" (both capitalised, without their year; the English is the Spanish where Wikidata has
none), "year", "lon", "lat", "coast_km", "cell", "participants" (the corsair
ones)}], "rules": {"coast_km": 5.0, "sack_km": 10.0, "corsairs": [qid]}, "figures": {"n_coastal", "n_placed",
"n_with_point", "n_items", "bic_share", "median_spacing_km", "by_community": {code: n}}, "left_out": {"no_point" |
"inland" | "no_hex" | "sack_not_corsair" | "sack_far": {"n", "qids"}}, "near_cells": [cell] (land hexes whose centre
lies 5 km plus a hex's circumradius or less from the coast), "retrieved"}`. The build fails, naming the cause, when no
corsair raid or fewer than two coastal towers are left. The lens `torres` and
`unciv.json`'s `summary.coast_raids` read it.

`unciv.json`'s `summary.coast_raids` (`pipeline/build/spain_unciv_raids.py`): `{"n_towers", "n_placed", "coast_km",
"sack_km", "bic_share", "median_spacing_km", "sacks": {"n", "first": [name (Text), year], "last": [name (Text), year]},
"med_share",
"coastal_tiles_med" (M, the Coastal tiles of the five Mediterranean communities at the start), "check_turns",
"raids_per_turn", "ransom_costs": [[from era, before era, gold]], "food_pct", "food_turns", "pop", "tech", "culture",
"nations": [INE codes], "retrieved", "texts": {"name", "event", "warned", "warned_effect", "pay", "pay_effect", "keep",
"keep_effect", "pedia", "pay_<gold>": Text}, "improvement": {"name": Text, "pedia": [Text]}}`.

The interims: `wikidata_silos.json` (`pipeline/sources/es/silos.py`) `{"retrieved", "items": [{"qid", "name" (es label)
| null, "kind": "s" | "g" | "z" | null, "points": [[lon, lat]], "year" (the latest inception) | null, "type" | null,
"area" | null, "demolished": bool, "municipality", "wiki"}]}`, vintage `Wikidata, YYYY-MM-DD`; `fega_silos.json`
`{"urls", "retrieved", "page": {the page's figures}, "owned": {"as_of", "total", "rows", "url"}, "sold": {"printed",
"rows": [{"locality", "province", "deed_year", "qids"}], "url"}}`, vintage `FEGA, YYYY-MM-DD`. `unciv.json`'s
`summary.grain_silo` (`pipeline/build/spain_unciv_silos.py`) holds FEGA's figures, the technology, the carry-over and
the Civilopedia lines as Text.
`summary.nursery_school` (`pipeline/build/spain_unciv_escuela_infantil.py`, A268-A269, E571) = `{"name": Text,
"tech": "Scientific Theory", "cost_standard": 300, "growth_pct": 10, "year": "2025-26", "avance": bool, "nation_0_2",
"age_lt1", "age_2" (Spain's rates, %), "top": {"code", "value"} (the community with the highest 0-2 rate), "pedia":
[Text…]}`, from the `educabase_escolarizacion` interim.
`summary.laws` (`pipeline/build/spain_unciv_leyes.py`, A358-A360, E668-E670) = `{"branch": "Gaceta de Madrid", "era":
"Industrial era", "priorities": {victory: 5}, "opener": [unique], "complete": [unique], "branch_pedia": [Text…],
"retrieved": "YYYY-MM-DD", "laws": [{"id", "name": Text, "boe", "title" (Spanish, verbatim, stored once), "number",
"published", "signed" | null, "in_force": bool | null, "updated" | null, "doc_url", "consolidated_url" | null, "era",
"uniques": [unique], "row", "column", "effect": Text, "pedia": [Text…]}]}`, from the `boe_leyes` interim
(`pipeline/sources/es/boe_leyes.py`): `{"retrieved", "cutoff": "1978-12-29", "laws": [{"id", "boe", "name": {es, en},
"title", "gazette": "Gaceta de Madrid", "number", "published", "pages": [first, last], "department" | null, "doc_url",
"pdf_url", "consolidated": null | {"signed", "in_force", "updated", "url", "eli"}}]}`. `in_force` is true when the
API's `estatus_derogacion`, `estatus_anulacion` and `vigencia_agotada` are all "N"; `consolidated` is null when the
API answers 404, which makes no claim either way. So `summary.laws.laws[].in_force` has three states: true (in
force by the API), false (the API answers and a flag is set: repealed, annulled or spent) and null (not in the
consolidated legislation: neither in force nor repealed).

### incendios_dia.json (lazy, Spain)

`pipeline/build/spain_incendios_dia.py`; read by the wildfires day-by-day lens (`web/js/ext/incendios`) the first time it
opens: `{"version": 1, "vintage": Text, "sources": ["nasa_firms_viirs", "effis_incendios"], "min_ha": 10000,
"window_days": 1, "domain": [1, D], "satellites": {"N": "Suomi NPP", "N20": "NOAA-20"}, "rules": {"point",
"perimeter", "window", "end", "days", "passes", "select", "merge", "credit": Text}, "retrieved": "YYYY-MM-DD", "fires": [{"id":
"203513", "name": "Ferreras de Arriba (Zamora)", "commune", "province", "area_ha": int, "effis_start": "YYYY-MM-DD",
"effis_end": "YYYY-MM-DD", "effis_end_days"?: int, "tz": "Europe/Madrid" | "Atlantic/Canary", "bbox": [x0, y0, x1, y1], "rings": [[x, y, x, y,
…]], "days": ["2022-06-16", …], "passes": [{"day": index, "time": "HH:MM" local, "sat": "N" | "N20", "n": int, "frp": MW
with 1 decimal}], "x": [int], "y": [int], "cells": [[cell, first day index, count]]}], "unseen": [{"id", "name",
"area_ha", "year"}], "hidden_by_inset": int}`. `fires` are the EFFIS perimeters of `min_ha` or more with at least one
VIIRS detection, largest first (E279); `unseen` those above the threshold with none. A fire's detections are the
type-0 FIRMS points whose pixel centre lies inside its perimeter and whose local day lies in [EFFIS start -
`window_days`, end + `window_days`] (E278). `days` are every local date from the first day with a detection to the last;
`passes` are in time order, and a pass's points are the next `n` of `x` and `y` (tenths of a map km), so the points are
sorted by pass with no pass column. `frp` is summed within a pass only. `bbox` and `rings` (the perimeter, flattened,
vertices closer than 0.1 km dropped) are in map km with 1 decimal. `cells` are the land hexes with a point: the day
(index) the satellite first saw fire there and the points over the whole fire. `domain` is [1, the longest fire's day
count] (at least 2). Points the Canary inset box hides are dropped and counted in `hidden_by_inset`. `effis_end_days` is there only when
EFFIS's end is its start plus that many whole days to the minute (F116): the panel then shows no end. The overlay
`incendios_dia.en.json` holds the English vintage and rules. `check(web_dir)` fails when the fire count is outside
10-60, a fire has no points or its passes do not add up to its points, a detection is in two fires, a FIRMS file of the
interim is near-real-time, the domain is not [1, D], fire 203513 has fewer than 1,000 points or its busiest day is not
2022-06-17, or the English overlay is missing; NOTEs list EFFIS ends of start plus whole days, unseen fires, hidden points and a file over 2 MB.

The interim `nasa_firms_viirs.json` (`pipeline/sources/es/firms.py`): `{"satellites": {"N", "N20"}, "versions": {file:
[version]}, "lon": [5 decimals], "lat": [5 decimals], "t": ["YYYY-MM-DDTHH:MM" UTC], "sat": ["N" | "N20"], "frp": [MW],
"conf": ["n" | "l" | "h"]}`, one entry per type-0 detection of every yearly VIIRS file. `effis_incendios` fires also carry
`id`, `commune`, `start` and `end` ("YYYY-MM-DD HH:MM", F116).
### ruido.json (lazy, Spain)

Built by `pipeline/build/spain_ruido.py` (`COUNTRIES = ("es",)`) from `sica_ruido` (F299), `_world`, `ine_padron`,
`aena_airports` and `siane`. Read by the `ruido` lens and its panel (`web/js/ext/ruido`, which adds the lens in the
browser after `aguas_bano`) through the cached `loadData`. A map without the file (the US) never asks for it. About
520 kB, plus `ruido.en.json` (the rules and the description).

```jsonc
{
  "version": 1, "source": "sica_ruido", "phase": 4, "due_year": 2022, "retrieved": "2026-12-04T…",
                                               // due_year: when the END asked for the round (art. 7), not a year
                                               // measured; the maps show 2021, many were delivered later
  "indicator": "Lnight", "threshold_db": 55, "step_m": 50, "bands": ["5559", "6064", "6569", "70"],
  "categories": ["road", "rail", "air", "industry"],
  "mapped": [cell, …],                         // land hexes any Lnight contour of any band reaches; the others → null
  "cells": {"<cell>": {"share": 12.345,        // % of the hex (land and sea) at 55 dB or more, every map's samples
                                               // once; only hexes with a share above 0
                       "by": {"road": 11.0, "rail": 1.2},   // each source's own share (they overlap)
                       "units": [i, …]}},      // indices into units, most loud area in the hex first
  "units": [{"key": "<pinned key>:<unit id>", "kind": "agglomeration" | "road" | "rail" | "airport",
             "name": "Zaragoza" | "A-2" | "<line>" | "<airport>", "road"?: "A-2", "province"?: "50",
             "stretch"?: "4", "icao"?: "LEMD",
             "author": "<institution>", "source": "all" | "road" | "rail" | "airport",
                                               // an agglomeration's figure: all sources together, else road traffic
             "people": {"5559": n, "6064": n, "6569": n, "70": n} | null,   // the map's own count; null: none at night
             "people_55": n | null, "municipalities": n,  // Getafe's and Torrejón's ×100 (in hundreds in their files)
             "cells": [cell, …],                 // land hexes its loud samples fall in; [] when it has no contour
             "near"?: true}],                    // cells is the land hex nearest its contours (too narrow or at sea)
                                                 // by kind, then name
  "coverage": {"agglomerations": 39, "airports": 12, "authorities": 30},
  "missing": {"agglomerations": [name], "authorities": [{"kind", "name"}],
              "big_municipalities": [{"ine", "name", "population"}], "padron_year": 2021,   // the year the maps show
              "grown": [{"ine", "name", "population", "padron_year": 2025}]},   // passed 100,000 after 2021
  "skipped": [{"file", "reason": "third_phase_xls" | "superseded"}],
  "rules": {"threshold": Text, "share": Text, "units": Text, "missing": Text},
  "description": Text, "home": "https://sicaweb.miteco.gob.es/datos-geoespaciales/4a-fase/",
  "vintage": "MITECO, SICA, 4.ª fase"
}
```

In the browser a land hex's value is the step (model.js `step`) of `cells[c].share`, 0 when `mapped` has it and
`cells` does not, null otherwise. `check` (`spain_ruido.check`) fails on a share outside (0, 100], a hex with a share
that is not mapped or not land, a unit line pointing nowhere, a unit whose bands do not add up to `people_55`, or a
changed anchor (Madrid 337,200 people with its road map, Zaragoza 137,449 with all sources, Getafe 8,900, Madrid's
road area at 55 dB or more 104.3 ± 0.5 km²), an agglomeration whose people in every band are not 0.1 to 1.5 times the
2021 Padrón of the municipalities its map covers (a file in hundreds gives 0.01; F299), or a file with units that have
loud contours and no figure next to units that have a figure and no contour (one unit named two ways; `UNLINKED` lists
the two looked at), and gives a NOTE when SICA's page offers or drops a file the pinned list has not.

Interim `sica_ruido`: `{"phase", "due_year", "step_m", "threshold_db", "retrieved", "files": [{"key", "file", "kind",
"author", "name", "label", "tables", "srs", "stray_features", "mapped": spans, "units": {id: {"people" | null,
"people_55" | null, "source", "municipalities", "sources"?, "reported"?, "loud": {category: spans}, "at"?: [x, y],
"aliases": [contour id]}}}], "api": {kind: {"units":
[{"id", "code", "name", "estudio"}], "institutions": [{"id", "name"}]}}, "pin_diff": {"new", "gone"}, "pinned": [row of
the CSV]}`. `reported` (agglomerations): people in every Lnight band of the figure's map, below 55 dB too. `at`: the
centre of the box of the unit's contours of any band, EPSG:3035 metres. `aliases`: contour ids that name the unit
another way (`unit_key`, `UNIT_ALIASES`); the unit's id is its figures'. People of `PEOPLE_IN_HUNDREDS` files are
already ×100. Spans are lattice samples ((j + ½)·50 m, (k + ½)·50 m) in EPSG:3035: `{"k": [j0, j1, j0, j1, …]}`, j0 ≤ j
< j1, merged.

### rutas.json (lazy, Spain)

`pipeline/build/spain_rutas.py`; read by the route lens and its panel (`web/js/ext/rutas`) the first time the lens
opens: `{"version": 1, "vintage": Text, "sources": ["osm_carreteras", "osrm_contraste", "cartociudad_salud"], "ring":
7, "speeds": [{"cls": "motorway", "kmh": 90, "name": Text}, …], "maxspeed_factor": 0.8, "motorway_kmh": km/h (the motorways' km ÷ their hours in the graph),
"cells": [cell with a departure point, ascending], "place": [index into places, per cell], "places": ["Calatayud (Zaragoza)", …], "codes":
[INE code of the municipality whose capital is the departure point, or "" for a hex without a capital, per place],
"term": [cell indices whose place is «término de» its name], "at": [lon, lat of each departure point, 4 decimals,
flattened, no two equal], "borrowed": {"<land cell without a departure point>": anchored cell}, "refs": ["", "A-2", …], "hops": {"n":
[hops from each cell, in cells order], "to": [cell index > from], "s": [seconds], "hm": [hectometres], "ref": [refs
index of the ref with most metres], "via": ["0123" neighbour directions from the first cell to the second]},
"contrast": {"osrm": {"median", "p10", "p90", "n", "of"}, "osrm_long": {…}, "cartociudad": {"median", "p10", "p90",
"n", "of", "gaps", "bands": [{"from_min", "to_min", "median", "p10", "p90", "n"}]}, "hexgraph": {"median", "p90",
"max", "n", "sources"}}, "rules": {"model", "points", "hexgraph", "contrast", "limits", "rounding", "credit": Text}}`.
Arrays are column-wise. A hop joins two departure points at most `ring` hexes apart, once (from < to); the browser
builds the adjacency both ways (one-way streets are ignored). A hop whose real path goes through a third departure
point within the ring of both ends is left out: it equals the sum of the two hops through that point (A87). The
directions of `via` are those of `HexGrid.neighbour` and `makeGrid().neighbour` (0 E, 1 SE, 2 SW, 3 W, 4 NW, 5 NE). The
overlay `rutas.en.json` holds the English vintage, speed names and rules. `check(web_dir)` fails when a hop is faster
than its straight line at 130 km/h or shorter than the line × 0.98, a `via` does not end at the hop's other cell, two
departure points share their `at`, the peninsula's departure points are not one network, the hex graph ÷ real graph median is over 1.04 or
its p90 over 1.12 (1.06 and 1.15 with a ring of 3), or the file is over 1.2 MB gzipped or its overlay over 30 kB; NOTEs
list the land hexes that borrow a departure point, a model ÷ OSRM median outside 0.9–1.1, the CartoCiudad routes more
than twice the model's time and 20 min over it (from the `_rutas` interim) and how far the departure points moved to
the road.

The interim `osm_carreteras.json` (`pipeline/sources/es/osm_carreteras.py`): `{"extracts": {region: "YYYY-MM-DD"},
"speeds": {class: km/h}, "maxspeed_factor": 0.8, "classes": [class], "restricted": {"listed", "dropped"}, "ways",
"repeated": {"ways", "segments"}, "nodes": [[lon, lat]], "a": [node], "b": [node], "s": [seconds, 0.1], "m": [metres],
"cls": [classes index], "ref": [refs index], "line": [[lon, lat, … inner points, 5 decimals, one every ~200 m, a → b]],
"refs": ["", …], "km": {class: km}, "km_maxspeed": share}`, in lon/lat, without hexes (A73). The interim `_rutas.json`
(the builder): `{"snap_km": {"median", "p90", "max"}, "borrowed": [cell], "gaps": [[o lon, o lat, d lon, d lat, CC
metres, CC seconds, model metres, model seconds]], "components", "loose_km"}`.

### expediciones.json (lazy, Spain)

`pipeline/build/spain_expediciones.py` (DECISIONS E309-E363) from `lenses.json`, `world.json`, `states.json`,
`wonders.json`, `novedades.json` and the interim `_lens_units` (below); read by `web/js/ext/expedicion` the first time
the visitor sends an expedition or opens a link to one. About 80 kB. No prose: the browser writes each card from the
files it already has (a lens's value and unit, a wonder's name and metrics, a novedad's title and line, a municipality's
and a province's name in `world.json`, a community's in `web/js/i18n/*/expedicion.js`), with their English overlays: a
sentence per lens and end with one figure rounded by `web/js/approx.js`, and the exact figures in its «Ficha»
(DECISIONS E369).
`expediciones.en.json` is written empty, like every overlay.

```jsonc
{
  "version": 2, "seed": "expediciones-1",
  "floor": {"residents": 1000, "source": "ine_padron", "year": 2025},   // municipal rates: Padrón residents of that year
  "kinds": ["lens", "wonder", "novedad"],
  "pattern": ["lens", "wonder", "lens", …],                // one round of the deal
  "piles": {
    "lens": [{"id": "income.max.es", "lens": "income", "ext": "max" | "min",
              "scope": "es" | "<community code of states.json>",
              "level": "municipality" | "province" | "community" | "comarca" | "hex",
              "value": 32612,                               // the units' own figure (_lens_units), or lenses.json values[cell]
              "units": ["28115"],                           // not on "hex": INE codes of the units named (tied, up to 3)
              "names": ["La Litera (Huesca)"],              // "comarca" only: the comarcas' names
              "cell": 2412,                                 // the place's hex nearest its mean centre
              "cells": [2412, 2413] | "states": [27],       // where it flies: hexes (a municipality's, a comarca's, tied
                                                            // hexes) or provinces (world.json index; a community's all)
              "floor": true}],                              // a municipal rate: only municipalities of floor.residents
    "wonder": [{"id": "whs-310", "cell": 2702}],            // wonders.json id; name, metrics and rule source come from there
    "novedad": [{"id": "padron-2025", "line": null | 1, "cell": 3309}]    // line: the placed line when the headline has no mark
  },
  "order": [[0, 17], [1, 4], …]                             // [kinds index, pile index], one per expedition
}
```

Expedition n is `order[(n - 1) % order.length]`: everyone's n is the same card, and a rebuild can change the cards to
come (E82). Each pile is in the order of sha256(`seed:id`). `check(web_dir)` fails when a lens card's lens is outside
`LENS_CARDS`, its end goes against `higher_is`, its level or floor flag is not its lens's, its value is not the figure
of every unit it names (or the lens's value on every hex it names) or not the extreme of its pool, a municipality it
names has fewer Padrón residents than the floor, the units it names are not the tie, the whole pool ties, its place is
not that of its units (or what a tie of hexes names), two cards share lens, end and place, its scope is not Spain or a
community with 20 land hexes, `floor.year` is not the Padrón's; when a wonder or novedad card points at nothing, a
cited source is not in `sources.json` or its vintage has no year, a pile is out of hash order, a card never comes up in
`order`, or two turns running (the last and the first too) fall in one province. Without `_lens_units` the unit cards
are not checked against their figures and `check` says so in a NOTE.

**The interim `_lens_units`** (`pipeline/build/spain_lens_units.py`, written by `spain`, DECISIONS E363): `{"year":
2025, "residents": {INE code: Padrón residents}, "cells": {INE code: [hexes]}, "lenses": {lens id: {"level",
"values": {code: figure, rounded like the lens}, "names"?: {code: name}, "cells"?: {code: [hexes]}}}}`. A lens builder
adds `units` to the lens it returns; `spain.py` takes them out before `lenses.json` is written. `values` holds the units
with a figure of their own (a municipality given what is left of its province is not there). A municipality's hexes
are those it holds most of, or the one with most of its residents; a comarca brings its own names and hexes.

### playa.json (lazy, Spain)

`pipeline/build/spain_playa.py`; read by the lens «¿A cuánto la playa?» (`web/js/ext/playa`) the first time it opens:
`{"version": 1, "vintage": Text, "sources": ["siane", "natural_earth_es", "osm_carreteras"], "km": [whole km from the
hex's centre to the nearest seashore, Spain's or a neighbour's, per grid cell; null off Spanish land], "coast": [places
index of that shore's municipality, or of the neighbour, per cell], "drive_min": [minutes by road from the hex's
departure point (own or borrowed) to the nearest departure point 3 km or less from Spain's coast, per cell; 0 when its
own is one; null without a departure point or a road to the coast], "drive_km": [road km, per cell], "drive_from":
[places index of the hex's departure point, per cell], "drive_term": [cells whose departure point has no municipal
capital, which the tooltip calls «término de …», ascending], "drive_to": [places index of the municipality of the
coast nearest the departure point reached, per cell], "places": ["Sagunt/Sagunto (Valencia/València)", "Portugal", …]
(names as SIANE and rutas.json write them, E72; a condominio's shore takes its province's name; a neighbour's name is
a Text), "coast_km": 5795, "borders_km": {"Portugal": 1207, "France": 632, …} (only the neighbours with a border at
this scale), "description": Text, "note": Text}`. Every per-cell array has `grid.size` entries. The overlay
`playa.en.json` holds the English vintage, description, note and neighbours' names. The coastline and the distances
follow F131, F132 and F133, the drive E318 (rutas.json's hops, multi-source). `check(web_dir)` fails when the coast is
outside 5,000–6,500 km, the borders add up to more than 3 % off the CIA World Factbook's 1,952.7 km
(https://www.cia.gov/the-world-factbook/countries/spain/, the entry updated on 3 December 2025, read on the Internet
Archive on 2 December 2026: the Factbook closed in February 2026), Portugal, France or Andorra is more than 10 % off its
Factbook length or Morocco (Ceuta and Melilla, 18.5 km) outside 10–25 km (Gibraltar's 1.2 km does not show at this
scale and is not checked), a land hex has no km or a hex off land has a value, a land hex next to a sea hex is more
than 15 km from the sea, the farthest hex is 400 km or more, Madrid's hex is outside 290–320 km, an island hex is 60 km
or more, a hex with a departure point (rutas.json) has no driving time, a hex more than 9 km from the sea has a
driving time of 0 or a road km shorter than its straight line minus 9 km (a hex's circumradius, 5.8 km, plus the 3 km
of a coastal departure point), a `drive_term` cell has no departure point, an index is out of range, or the file is
over 90 kB gzipped.

### parque.json (lazy, Spain)

`pipeline/build/spain_parque.py`; read by the lens and panel «Pon tu parque» (`web/js/ext/parque`) the first time the
panel opens: `{"version": 1, "sources": ["miteco_zonificacion_renovables", "global_wind_atlas",
"pvgis_irradiacion", "power_plants_es"] (the panel names each with its vintage from sources.json), "step_km": 0.5, "classes": [{"id": "maxima" | "muy_alta" | "alta" |
"moderada" | "baja", "name": Text, "color": "#rrggbb"}] (MITECO's classes 0 to 4, Máxima first), "counts": {"eolica":
[five counts per land hex (land rows, A467; all zero for a hex without points), in the order of classes],
"solar": [...]}, "spain": {"eolica": [the five shares of all the points, %, one decimal], "solar": [...]}, "note":
Text (the Ministry's caveats and the sampling error), "summary_url": the model's executive summary, "rule": Text (the
game's rule, a convention)}`. The counts are the points of `spain_lattice.land_points` every 0.5 km (348 per hex)
inside a SIANE municipality, each taking the class of the interim cell that holds it (DECISIONS F219). Wind,
irradiation and MW are not in the file: the browser reads `wind_speed`, `solar_ghi` and `renewables_mw`. The overlay
`parque.en.json` holds the English class names, note and rule. `check(web_dir)` fails when a technology does
not have five whole counts ≥ 0 per land hex, a hex has points in one technology and none in the other, a land
hex of the Canary Islands, Ceuta or Melilla has no point, more than 0.5 % of the land hexes have none, or the file is
over 80 kB gzipped; a NOTE when a downloaded zip's sha256 is not the pinned one. Its PASS line prints the size of
each technology's frontier, counted from the file and the two lens files with the figures rounded as the browser rounds
them (`frontier_sizes`).

The interim `miteco_zonificacion_renovables.json` (`pipeline/sources/es/miteco_zonificacion.py`): `{"vintage",
"step": 0.005, "crs": {"pb": 25830, "c": 32628}, "classes": ["maxima", "muy_alta", "alta", "moderada", "baja"],
"tech": {"eolica": [window, window], "solar": [window, window]}}`, each window `{"name": "peninsula" | "canarias",
"lon0": west edge, "lat0": north edge, "dlon": 0.005, "dlat": 0.005, "width", "height", "values": a string, one
character per cell row-major from the north, "0"-"4" for the class of the 25 m pixel under the cell's centre, "." where
the file has none}` over the two windows of `rasters.py` (2760 × 1760 and 980 × 380 cells; about 10.5 MB).

### eclipses.json (lazy, Spain)

`pipeline/build/spain_eclipses.py` (the engine is `pipeline/build/besselian.py`); read by the lens «Eclipses de Sol»
(`web/js/ext/eclipses`) the first time its panel opens: `{"version": 1, "vintage": Text, "sources": ["nasa_eclipses",
"ign_eclipses"], "acknowledgement": NASA's credit line, "ign_citation": "© Observatorio Astronómico Nacional. Instituto
Geográfico Nacional, 2025", "eclipses": [{"id": "2027-08-02", "kind": "total" |
"annular", "date": "2027-08-02", "dt_s": 71.7, "elements": {"t0_tdt", "x", "y", "d", "l1", "l2", "mu", "tan_f1",
"tan_f2", "valid"} (NASA's polynomials as printed), "c1", "c2", "max", "c3", "c4", "set", "obs", "alt": [one per
land hex (land rows, A467)], "spain": {"first_c1", "last_c4", "first_central", "last_central", "central_hexes", "longest": {"cell", "s",
"place"}, "least": {"cell", "obs", "place"}, "min_obs", "provinces", "sunset_hexes", "sunset_before_max"}, "headline":
Text, "fold": [Text], "note": Text (the eclipse's caveats; the sunset's only when `sunset_hexes`), "checked":
{"municipalities", "contact_median_s", "contact_p95_s", "duration_p95_s", "central_disagree", "disagree_limit_km"}}],
"description": Text}`. Times are UTC seconds from 00:00 of the
eclipse's date: `max` the maximum, `c1`/`c2` stored as max − C1 / max − C2 and `c3`/`c4` as C3 − max / C4 − max, `set`
the sunset when the Sun sets between C1 and C4 (else null); `c2` and `c3` are null outside the central path; `obs` is
the share of the Sun covered at the visible maximum (the maximum, or the sunset before it) in ‰, never 1000 for a
partial eclipse; `alt` the Sun's altitude at the maximum, whole degrees. Each of these columns is then delta-coded
along the land hexes: a value is the difference from the previous non-null one of its column, and a null stays null
(`decode()` in the builder and in `model.js` undo it). The central seconds with the Sun up are C2 to C3, or to the
sunset. All of it is at the hex's centre at sea level (DECISIONS A170, E453). The overlay `eclipses.en.json` holds the
English vintage, headlines, folds, description and note. `check(web_dir)` fails when an eclipse is missing, a column is
not one per land hex, a land hex lacks C1, the maximum or C4, the contacts are out of order or C2 and C3 are not both
there or both missing, a hex sees the eclipse more than 600 s outside NASA's validity window, an obscuration is outside
0–1000 ‰, Ceuta's hex in 2027 is outside 280–300 s or not the longest totality, the IGN median contact difference is
above 8 s or its 95th percentile above 15 s, more than 1.5 % of the municipalities disagree on central or not, one
disagreement is more than 12 km from the path's limit and not within 2 min of the sunset (E456), or the file is over
90 kB gzipped.

### cazador_presa.json (lazy, Spain)

`pipeline/build/spain_cazador.py`; read by the panel «Cazador y presa» (`web/js/ext/cazador`) the first time it opens:

```
{"version": 1,
 "atlas": {"conejo" | "corzo" | "jabali": {
    "values": [whole percent 0-100 of the hex inside the 2007 atlas's 10 km UTM squares of the species, per grid
               cell; null off Spanish land],
    "description": Text, "note": Text}},
 "harvest": {"label": "Anuario de Estadística Forestal 2024",
    "header": "Número de capturas de caza en la campaña 2023-2024 principalmente (…)",   // the sheet's subtitle, verbatim
    "spain": {"hunted": {"conejo", "corzo", "jabali", "ciervo", "gamo"}, "released": {"conejo", "corzo", "jabali"}},
    "method": {"quote", "url", "page"},                 // the methodology's definition of a capture
    "provinces": [per world.json state: {"km2": 7943.7 (SIANE, 0.1 km²), "conejo", "corzo", "jabali", "ciervo",
                  "gamo": animals hunted or null (a blank cell)}
                  | null (no row in the sheet: Gipuzkoa, Ceuta, Melilla)]},
 "pairs": [{"predator": "lynx", "prey": ["conejo"], "line": Text, "quote", "cite": {"url", "page", "title"}},
           {"predator": "wolf", "prey": ["corzo", "jabali"], "line": Text, "quote", "cite"}]}
```

The atlas lenses' names come from the panel's i18n keys and their unit and scale from the `lynx` lens. The quotes,
headers and titles are the Spanish of their files, in both languages. `cazador_presa.en.json` holds the English
descriptions, notes and lines. The harvest lenses themselves (`caza_conejo`, `caza_corzo`, `caza_jabali`) are in
`lenses.json` (`values_by: "state"`, animals per 100 km² of the province). `check(web_dir)` fails when one of them is
missing, out of the Fauna group, not written per province, has a negative value or fewer than 40 provinces with a
figure; when an atlas array is not one value per cell, a value is outside 0-100 or fewer than 300 hexes are above 0; or
when the file is over 30 kB gzipped (DECISIONS A166, E445-E447).

The lens `repoblacion` (`pipeline/build/spain_repoblacion.py`, DECISIONS E576) is in `lenses.json`, right after
`wildfires` in the hazards group: `values_by: "state"` and `labels_by: "state"` (one value and one tooltip line per
province, `names`), `format: "float"`, `decimals` 2, `whole_from` 10, `scale: "log"`, `higher_is: "neutral"`, source
`miteco_repoblaciones` with `also_sources: ["effis_incendios"]`, `null_label`, `note`, `touch_details`, and `national`
(basis `source`: the sum of planting over the sum of burnt, over every province-year with a planting figure; it is
not the Unciv aftermath's all-Spain figure). The value is Σ (protective + productive) over the years the province has
a planting figure ÷ Σ the area of the EFFIS fires EFFIS places in the province in those same years
(`effis.province_code`, islands to their province) × 100, within the years both interims cover; 0 when its rows say 0
planted; null without a planting figure in any year or with nothing burnt in its years. `check(web_dir)` rebuilds the lens from the
interims and fails when it is missing, not right after `wildfires`, its province values, note or `national` differ, or
fewer than 45 provinces have a value.


### choques_animales.json (lazy, Spain)

`pipeline/build/spain_choques.py`; read by the lens «Accidentes con animales» (`web/js/ext/choques`) the first time it
opens (DECISIONS A391-A393). Each DGT row is «un accidente de tráfico en el que ha estado implicado un animal»; the
keys and the code call them crashes:

```
{"version": 1, "year": 2025,
 "updated": {"dgt_animales": "2026-10-21", "ign_hitos": "2026-12-04"},   // the DGT page's update, the posts' fetch
 "species": [{"id": "jabali" | "corzo" | "ciervo" | "perro" | "otros_silv" | "otros_dom" | "sin_id",
              "codes": [TIPO_ANIMAL_1F codes], "kind": "wild" | "domestic" | "unknown"}],   // the panel's order
 "roads": ["A-1", …],                       // the DGT's road names as it writes them, sorted
 "crashes": {                               // columns, one entry per DGT row, sorted by province, road, km
   "prov": [world.json state index], "cell": [grid cell | -1 not placed], "sp": [species index],
   "month": [1-12], "hour": [0-23, the hour in the report], "road": [roads index | -1 none], "km": [whole km]},
 "unplaced": {"noroad", "noname", "nopost", "ambiguous", "gap", "offland": crashes},
 "provinces": [per world.json state: {"unplaced": {reason: crashes, only those above 0}}
               | null (Cataluña and País Vasco: the DGT publishes neither)],
 "victims": {"crashes", "dead30", "hospital", "light", "by_sp": {species id: the same four}},
 "agreement": {"with_muni", "inside", "within2", "within5", "beyond5"},   // placed crashes with a municipality vs its
                                                                          // SIANE outline (0, ≤ 2, ≤ 5, > 5 km)
 "posts": {"named_roads", "unnamed_roads", "unasked_roads", "outside_spain"},
 "out_cells": [land cells of Cataluña and the País Vasco],
 "lens": {"description", "note", "out_label", "credit", "scope": Text, "ramp": ["#…", …]}}
```

The browser counts every filter from the columns (`ext/choques/model.js`): the lens's values (0 on every land hex of a
published province, null on `out_cells`), its square-root domain [0, the 98th percentile of the hexes above 0], the strips, the
roads and the tooltip. `choques_animales.en.json` holds the English texts. `check(web_dir)` fails when the crashes are
not the source's rows, the species do not add up, less than 95 % are placed, the municipal agreement (inside or within
2 km) is under 98 %, the unplaced reasons do not add up, a cell is out of range, outside the crash's province and its
neighbours or in Cataluña or the País Vasco, the English overlay is missing, or the file is over 200 kB gzipped; it notes
the unplaced crashes by reason and province, the unnamed roads and the size.
### rci.json (lazy, Spain)

`pipeline/build/spain_rci.py` (DECISIONS A158, E429–E431); read by the lens «Residencial, comercial, industrial»
(`web/js/ext/rci`) the first time it opens. It comes from the interim of `catastro_municipios` (F162), whose record per
municipality has, besides the totals, `uses: {residencial, comercial, oficinas, hosteleria, espectaculos, industrial,
almacen, solar, cultural, deportivo, religioso, sanidad, singular: properties}`, `use_values: {same ids: € | null}`
(null when the Catastro hides a use with fewer than 3 properties; a merged municipality adds up the parts that publish
it, null when none does) and `hidden_units: {same ids: properties}` (those of a hidden value, counted part by part in a
merger). `parse()` fails when a municipality is in RUSTICA without an URBANA row.

```jsonc
{
  "version": 1, "vintage": Text, "year": 2026, "source": "catastro_municipios",
  "classes": [{"id": "r" | "c" | "i", "name": Text, "uses": [interim use ids], "color": "#rrggbb",
               "stands": Text}],                          // spain_rci.CLASSES; stands names it in «Qué destaca»
  "national": {"r": 0.872, "c": 0.0683, "i": 0.0598},     // Spain's shares of R+C+I properties, 4 decimals
  "share": {"r": [...], "c": [...], "i": [...]},          // per grid cell, 3 decimals; all three null or none
  "top": [0 | 1 | 2 | 3 | null, ...],                     // per cell: «Qué destaca», the location quotient's class when
                                                          // it reaches stands_out, else 3 (plain)
  "count": {"r", "c", "i", "n", "c_islands"},             // hexes of each top category; C hexes in Baleares and
                                                          // Canarias (spain_rci.ISLANDS), said in the description
  "municipal": {"r": [...], "c": [...], "i": [...]},      // per map county (world.json counties), its own shares,
                                                          // 3 decimals; null when foral. The fold names it apart
                                                          // from the hex's pooled figure
  "plain": {"id": "n", "name": Text, "color": "#rrggbb"}, // «Ninguno destaca», spain_rci.PLAIN
  "stands_out": 2,                                        // spain_rci.STANDS_OUT, a game convention (E430)
  "domains": {"r": [lo, hi], "c": [...], "i": [...]},     // lenses.percentile_domain of each share
  "others": {"almacen", "solar", "publicos", "otros", "total"},  // Spain's properties outside the three; otros =
                                                          // UURBANAS − the thirteen uses; total = UURBANAS
  "value_share": {"r", "c", "i", "hidden_units"},         // Spain by cadastral value over the values shown;
                                                          // hidden_units = Σ the interim's hidden_units of R, C, I
  "leaders": {"c": [{"code", "name", "share", "residents"} × 3], "i": [...]},  // FLOOR residents or more
  "small_industry": 0.29, "small_residents": 500, "floor": 1000,  // the description's rural fact (said floored,
                                                          // 28 %, so «o más» holds); leaders' floor
  "foral": ["01", "20", "31", "48"],
  "description": Text, "note": Text, "domain_note": Text, "null_label": Text
}
```

A hex adds up each class's properties and the three classes' properties of its municipalities, each × the share of its
residents the hex holds, and divides (E145's convention). A hex whose municipalities are all foral is null; a mixed hex
leaves the foral part out. The build fails when the hexes' properties of a class drift more than 0.1 % from Spain's
total, a hex's shares do not add up to 1 ± 0.002, or a land hex is null without being all foral. The overlay
`rci.en.json` holds the English texts. `check(web_dir)` fails when an array is not one per grid cell, a hex has some
shares null and others not, a hex's shares do not add up to 1, `stands_out` or `plain` are not the module's, `top`
is not the location quotient's of `share` and `national` (with the threshold), `count` does not tally `top`, a
municipality's shares are half null or do not add up to 1, a hex off the land has a value, the file is over 75 kB
gzipped (it is lazy; `municipal` is half of it) or its source is not in sources.json; a
missing file is a NOTE on Spain and nothing on other maps.

### vecinos.json (lazy, Spain)

Built by `pipeline/build/spain_vecinos.py` (`COUNTRIES = ("es",)`) from `ine_censo2021_microdatos` (F167) and
`cities.json`; read by the City View's Citizens section (`web/js/ext/cityView/vecinos.js`, A168) when the site lists it
in `country().data`. A map without the file (the US) keeps `citizens.json`. About 173 kB, 17 kB gzipped, plus
`vecinos.en.json` (the English vintage, rule text and sentences).

```jsonc
{
  "version": 1, "year": 2021, "vintage": Text, "sources": ["ine_censo2021_microdatos"],
  "rule": {"k": 3, "min_municipality": 10000, "age_band": 5, "top_band": 85, "per_city": 30, "shown": 10,
           "text": Text},                 // the privacy statement of the fold (A169)
  "phrases": {"who": [Text], "study": [Text], "work": [Text], "home": [Text]},  // who: sex, age band and birth
                                          // whole sentences, each once; the browser joins a person's in this order
  "cities": {
    "<city id>": null                     // no member municipality identified by INE (over 10,000 residents)
      | {"sample": int,                   // people of INE's sample in the identified members
         "eligible": int,                 // of them, those who pass A169
         "munis": int, "members": int,    // identified members, all members (cities.json counties)
         "people": [                      // 30, three sets of ten (E449): each set a third of each sex and group;
                                          // 10 or 20 when the members hold fewer than 30
           {"row": "workforce" | "age",   // figures.js row: workers whose occupation has a figure, else by age band
            "fig": "healer",              // a key of figures.js CATEGORY_COLOR[row] (an art convention)
            "sex": "w" | "m",             // long or short hair on the figure (people.js `sex`)
            "p": [who, study, work, home]}]}  // indices into phrases; study and work are -1 for a child
  }
}
```

Every city of `cities.json` has a key. `check(web_dir)` fails on a missing key, a city with no people or a number that is
not 10, 20 or 30, a phrase index out of range (or -1 for who or home), a figure `figures.js` cannot draw, a city not in
`cities.json` or a rule other than k ≥ 3 and three sets of ten; with the interims at hand it warns when a province's
sample is outside 9-11 % of its 2021 Padrón.

### tren_coche.json (lazy, Spain)

`pipeline/build/spain_tren_coche.py` (DECISIONS A150, A151, E413-E416, F158) from the `_world`, `siane`,
`horarios_tren` and `osrm_contraste` interims and `transit.json`, `rutas.json` and `cities.json`; read by the lens «¿Tren o coche?»
(`web/js/ext/trenCoche`) the first time it opens, and by the panel «De A a B» (`web/js/ext/rutas`) together with
`rutas.json` (in the background: the car shows first). The advisors read it when built (`spain_consejeros`
`OPTIONAL`). About 1.4 MB, 150 kB gzipped.

```jsonc
{
  "version": 1, "vintage": Text,                        // transit.json's vintage + rutas.json's OSM date
  "sources": ["horarios_tren", "osm_carreteras", "osrm_contraste", "siane"], "date": "2026-12-09",   // the timetable's day
  "params": {"access_km": 30, "access_kmh": 40, "change_min": 10, "walk_km": 1.5, "tie_min": 15, "wide_min": 60,
             "game_margin": 0.2, "game_km": 60},
  "madrid": 9492,                                       // the hex of Madrid's urban area (cities.json)
  "lens": {"format": "category", "categories": [{"id", "name": Text, "color", "description": Text} × 7],
           "values": [category | null per cell], "description": Text, "note": Text, "null_label": Text},
  "train_to": [minutes | null per cell], "to_station": [stations index | null],   // == transit.json lens.values / station
  "train_from": [minutes | null per cell], "from_station": [stations index | null], // Madrid → hex, the mirror rule
  "near_to": [cell], "near_from": [cell],               // hexes whose best station is Madrid's: no train journey
  "car": [seconds | null per cell],                     // by road from Madrid's departure point to the hex's (own or borrowed)
  "car_contrast": {"median", "p10", "p90", "n", "max_off", "of"},   // car ÷ OSRM over osrm_contraste's long trips
  "borrowed": {"cells": [cell], "places": [rutas.json place name], "term": [0 | 1]},   // hexes without a road of their own
  "stations": [name],                                   // transit.json's stations, same order
  "madrid_to": [[min, "HH:MM", "HH:MM", changes, Madrid's station, legs] | null per station],
  "madrid_from": [[…] | null per station],              // the same, from Madrid, written forward
  "areas": [{"id": "46250", "cell": 11434, "stations": [stations index]}],   // cities.json order, Madrid among them
  "pairs": {"a": [areas index], "b": [areas index], "min": [minutes], "dep": ["HH:MM"], "arr": [...],
            "changes": [n], "board": [stations index], "alight": [station], "legs": [[[label | null, from, to], …]]},
  "rules": {"compare", "train", "car", "game", "credit": Text}
}
```

A station in `madrid_*`, `alight` and `legs` is an index into `stations`, or the stop's own name for a stop that is
not a shown station. The lens's category compares the train and the car as the map shows them (`rutas/model.js`
`roundMinutes`): d = car - train in minutes; 2 when |d| < `tie_min`, 1 or 3 when it is up to `wide_min`, 0 or 4 above
it (the train first for d > 0), 5 for a hex with a road to Madrid but no `train_to`, 6 for a hex of `near_to` (its
best station has a stop inside Madrid's municipality, so `train_to` is only the straight line to it; its row of
`madrid_to` is null), null without a road. `pairs` are the ordered pairs of non-Madrid areas with a journey that day:
it leaves from the best station within `access_km` of `a`'s hex (E101's rule; `min` includes the way there at
`access_kmh`) that is nearer `a`'s hex than `b`'s and none of `b`'s, and reaches any station inside `b`'s SIANE
municipality. `train_from` reads the timetable
backwards (`csa.reversed_connections`). Every per-cell array has `grid.size` entries; the overlay `tren_coche.en.json`
holds the English category names and descriptions, lens texts, rules and vintage. `check(web_dir)` fails when
`train_to`/`to_station` differ from transit.json's lens, Madrid's hex is not 0 s by car, a category disagrees with its
two times, a land hex with a car time has no category, a station or area index is out of range, the pairs' columns
differ in length, a pair has no journey, a hex's train time is not its station's journey plus at most the way to
it (or a `near_*` hex has a journey row), a Madrid row or pair beats the straight line at 350 km/h (`spain_transit.FASTEST_KMH`), `areas` are
not the cities with a station inside their municipality (when the interims are at hand), or the file is over 200 kB
gzipped or its overlay over 20 kB; NOTEs give the hexes per category, the car's contrast with OSRM, the pairs and the game's pool (pairs more than
`game_km` apart, joined by road, with a winner by `game_margin`) and the largest gap between `train_to` and
`train_from`.

### primer_ultimo.json and ida_vuelta.json (lazy, Spain)

`pipeline/build/spain_primer_ultimo.py` (DECISIONS A244, A245, E544-E546, F222) from the `_world`, `siane` and
`horarios_tren` interims and `transit.json` and `tren_coche.json`. `primer_ultimo.json` (about 17 kB, 6 kB gzipped) is
read by `web/js/ext/transit` with `transit.json`, for the first and last train in a station's tooltip;
`ida_vuelta.json` (about 154 kB, 43 kB gzipped) by the panel «De A a B» (`web/js/ext/rutas`, through
`ext/trenCoche/idaVuelta.js`) with `tren_coche.json`, in the background.

The `horarios_tren` interim carries, besides the day's `trips` and `stops`, `night`: the next day's trips with a
boardable departure before 03:00 (`trenes.NIGHT_END`), shaped as `trips` and timed on their own service day, from the
feeds that built the day and whose file covers the next one (a trip calling at a stop not in `stops` is left out), and
`night_date`: that next day, or null (and `night` empty) when a core feed's file ends on the day. The builder raises
on an interim without them (processed before F222). A station's last train is its latest boardable departure before
03:00 the next morning over the day's trips and these, 24 h later; the day trips are routed over both too.

```jsonc
// primer_ultimo.json
{
  "version": 1, "vintage": Text, "sources": ["horarios_tren"], "date": "2026-12-09",   // transit.json's vintage
  "night_date": "2026-12-10" | null,
  "params": {"day_start_min": 180},                     // the traveller's day starts at 03:00
  "stations": [[first_min, last_min] | null per transit.json station],   // minutes of the service day; last may be >= 1440
  "rules": {"span": Text}
}
// ida_vuelta.json
{
  "version": 1, "vintage": Text, "sources": ["horarios_tren", "siane"], "date": "2026-12-09",
  "params": {"day_start_min": 180, "min_stay_min": 120, "change_min": 10},   // change_min: the lens's, for "tight"
  "madrid": {"to_first": [[dep, arr] | null per station], "to_last": [...],   // station → any stop of Madrid
             "from_first": [...], "from_last": [...]},                       // Madrid → the station, written forward
  "areas": [area id],                                   // tren_coche.json's areas, same order, Madrid among them
  "first": [[dep, arr] | null × n²], "last": [[dep, arr] | null × n²],   // row-major a*n+b, from a's municipal stops to b's
  "rules": {"day": Text, "stay": Text}
}
```

Times are minutes of the service day, floored as the timetable's clock writes them. A `*_first` / `first` journey is
the one that leaves at `day_start_min` or later and arrives first; a `*_last` / `last` one leaves last (from
`day_start_min` too); a way back can be a next-day train, from 1440 on. A station with a stop inside Madrid's municipality has null `madrid` rows, and Madrid's row and
column of `first`/`last` are null (it has the per-station arrays). The browser works out the stay: the last
departure back minus the first arrival out (`to_first` with `from_last` for a hex → Madrid, `from_first` with `to_last`
for Madrid → a hex, `first[a*n+b]` with `last[b*n+a]` between two areas); a stay under `change_min` is "tight" (no time to change
trains, perhaps the same train going on), under `min_stay_min` "short". Overlays `primer_ultimo.en.json` and
`ida_vuelta.en.json` hold the English rules and vintage. `check(web_dir)` fails when the spans are not one per station
of transit.json, a station with trains has no span or one outside the traveller's day, a train leaves within 60
minutes of 03:00 (with the interims at hand; none on one side of it is a NOTE), the `madrid` arrays are not one per station, `areas` differ from
tren_coche.json's, `first`/`last` are not n² long, a journey leaves before 03:00 or arrives before it leaves, a Madrid
journey that leaves before 24:00 is shorter than that station's `madrid_to`/`madrid_from` minutes (or has a journey where those have none),
a journey beats the straight line at 350 km/h, or a file is over 20 kB (`primer_ultimo.json`) or 100 kB
(`ida_vuelta.json`) gzipped; NOTEs give the night gap, the stations with the last train after midnight, the earliest
first and latest last, and the day trips with Madrid and between areas. A missing file is a NOTE.

### camino.json (lazy, Spain)

`pipeline/build/spain_camino.py`; read by the game's Camino tab (`web/js/ext/game/camino.js`, drawn by
`caminoPanel.js`) the first time the tab opens or a win stamps the credencial: `{"version": 1, "route": {"id": "ES01",
"name": Text}, "source": "caminos_santiago", "vintage": Text, "attribution": "Obra derivada de Rutas de Caminos de
Santiago 2020-2026 CC-BY 4.0 FEAACS" (the CNIG's Tipo 3 formula, word for word), "attribution_url":
"https://www.caminosantiago.org/cpperegrino/comun/inicio.asp", "holy_year_source": the Xunta page of the Holy Year rule,
"km": 763.55 (the sum of the stages), "stages": [{"n": 1, "id": "ES01a01a", "from": "Saint-Jean-Pied-de-Port", "to":
"Roncesvalles", "km": 24.39 (the km in the heading of its FEAACS page; the WMS `longitud_etapa` can differ by a few
hundred metres), "url": its FEAACS page, "cells": [grid cells in order, a chain of neighbours, Spanish land only],
"end": the grid cell of the stage's end point, "municipality": INE code of the SIANE municipality holding that point,
"province": its first two digits; only on a stage whose line runs back over itself (33a): "km" is the difference of
the FEAACS town tables' «Kms. a Santiago» between the previous page's last town and its own page's last town (20.19),
"listed_km" the km in its page's heading (30.23) and "line_km" the km measured on the line without its retraced
stretch (19.4)}]}`. Towns are written as the FEAACS writes them, in both languages, except the corrections in
`caminos_santiago.NAMES` (El Burgo Raneros → El Burgo Ranero, INE 24024; Saint Jean Pied de Port →
Saint-Jean-Pied-de-Port, INSEE 64485); the overlay `camino.en.json` holds the route's English name and the vintage.
The route is E405, the hexes E406. `check(web_dir)` fails without 33 stages, on a stage with no hex, a hex off Spain's
land, cells that are not a chain of neighbours, a stage whose first cell is neither the previous stage's last cell nor
its neighbour, a stage whose `from` is not the previous stage's `to`, a last stage that does not end in Santiago de
Compostela (15078), or a `km` that is not the sum of the stages.

### vida.json (lazy, Spain)

`pipeline/build/spain_vida.py` from `ine_vida`; read by the game's «Una vida» tab (`web/js/ext/game/vida.js`, drawn by
`vidaPanel.js`) the first time the tab opens: `{"version": 1, "source": "ine_vida", "vintage": Text, "first": 1975,
"last": 2025 (the latest year every table shares), "first_year": {"mar": 1976, "fer": 1975, "mort": 1975, "ind": 1975}
(the year of each series' first row), "ages": {"mar": [14, 60], "fer": [15, 49]} (the first and last age of a rate row;
14 is INE's «Menos de 15», 60 «60 y más», 15 «15 y menos», 49 «49 y más»), "starts": [0, 1, 5, 10, …, 95] (the first
age of each abridged mortality group), "max_age": 120, "scale": {"rate": 100, "q": 1000000}, "tables": {key: {"id":
INE table, "url": its INE page, "title": Text}} (keys `marriage_rates`, `marriage_index`, `marriage_age`,
`fertility_rates`, `fertility_index`, `maternity_age`, `unmarried`, `sex_ratio`, `mortality_1975`, `mortality_1991`),
"provinces": ["01", …, "52"], "filled": {province: [years whose birth-order rates were filled from Spain's shares]},
"folder": "vida"}`. Province names come from `world.json`. The overlay `vida.en.json` holds the vintage and the tables'
titles in English.

`data/vida/<province>.json`, numbers only (no overlay), one per province of `provinces`: `{"mar": {"f"|"m": [[47 ints:
first-marriage rates per 1,000 of ages 14 to 60, × rate] per year from first_year.mar]}, "fer": {"1"|"2"|"3"|"4": [[35
ints: fertility rates per 1,000 women of ages 15 to 49, × rate] per year from first_year.fer]}, "mort": {"f"|"m": [[the
death risk ₙqₓ of each closed group from age 0, × q; then the open group's death rate, × q] per year from
first_year.mort]}, "ind": {"e0": {"f"|"m": [...]}, "mar_age": {"f"|"m": [...]}, "mar_index": {"f"|"m": [...]}, "icf":
{"1"…"4"|"all": [...]}, "mat_age": {"1"…"4"|"all": [...]}, "unmarried": [...], "sex_ratio": [...]}}`, each indicator ×
rate per year from first_year.ind, null where INE has none (the order figures of the filled years). The open group
starts at `starts[len(row) - 1]`: 95 for most provinces from 1991, 90 for Ceuta and Melilla, 85 or 80 before. Order
4 is INE's «Cuarto y más». `check(web_dir)` fails on a missing or extra province file, a series without one row per
year to `last`, a mortality row with more groups than `starts`, marriage or order rates whose sum ÷ 1000 is off INE's
index by more than 0.007 (filled years apart), a file over 40 kB gzipped or a folder over 5 MB; it notes the filled
province-years (E665, E666).

### peregrino.json (lazy, Spain)

`pipeline/build/spain_peregrino.py`; read by the Camino tab's «Andar en agosto» (`web/js/ext/game/agosto.js`, drawn by
`agostoPanel.js`) the first time the tab renders: `{"version": 1, "sources": ["osm_fuentes", "caminos_santiago",
"aemet_rocio", "aemet_normales_provincias"], "osm_vintage": Text ("OpenStreetMap, descargado el 3 de diciembre de
2026"), "rocio_vintage": "1991-2020", "attribution": {"openstreetmap": Text ("© colaboradores de OpenStreetMap (ODbL)"),
"osm_url": "https://www.openstreetmap.org/copyright", "feaacs": the CNIG's Tipo 3 formula (as camino.json's),
"feaacs_url", "aemet": "AEMET"}, "buffer_km": 0.25, "track_km": 0.5, "stages": [{"n", "id", "from", "to", "km"
(camino.json's), "at": [lon, lat] (the line's midpoint, for the 15 August sun), "towns": [{"name", "km"}…] (increasing,
the last {"name": to, "km": km}), "towns_from": "next" | "santiago" (which column of the FEAACS table placed them),
"chain_km" (that column's chain), "scale" (km / chain_km, or 1 within 0.05 km), "scaled" (scale more than 2 % from 1),
"fountains": [{"km", "x", "y"}…] (sorted by km; x, y in world units, 0.1), "heat": [{"km" (where the stretch starts; the
first 0), "cell", "tmin", "tmax" (August means, °C), "from": "grid" | "province"}…], "track": [[x, y]…] (the line in
world units every `track_km` of the stage's km, the last point its end, so the last step is shorter)}]}`. Town names are
the FEAACS's with two typos corrected and a nearby municipality's accents (E405, E526); the overlay `peregrino.en.json`
holds the English vintage and credit. `check(web_dir)` fails without 33 stages, with ids that differ from camino.json's,
on a town or fountain outside [0, km], towns not increasing or not ending at the stage's end, heat stretches that do not
start at 0 and increase below km, a stretch with tmin ≥ tmax, a track not one point every 0.5 km, or a point outside the
world box; it notes the `scaled` stages and the three longest stretches without a mapped fountain. Missing on Spain is a
NOTE (the August walk is off). A derived database of OpenStreetMap data, offered under the ODbL (E527).
### bodas.json (lazy, Spain)

Built by `pipeline/build/spain_bodas.py` (`COUNTRIES = ("es",)`) from `ine_matrimonios` (table 77172, F226). Read by
«Bodas del mes» and its panel «Cuándo se casa España» (`web/js/ext/bodas`) the first time the panel opens; a map
without the file (the US) never asks for it, and a map without the lens `religious_weddings` does not install the
extension. About 10 kB, plus `bodas.en.json` with the English vintage and notes. Counts only: the index the lens paints
(weddings per day of the month over the year's mean per day, E552) is computed in `web/js/ext/bodas/model.js` alone.

```jsonc
{
  "version": 1, "source": "ine_matrimonios", "vintage": Text, "year": 2025,
  "table_url": "https://www.ine.es/jaxiT3/Tabla.htm?t=77172",
  "days": [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31],   // the year's months (calendar.monthrange; 29 in a leap year)
  "forms": ["total", "civil", "religious"],
  "min_year": 120,                        // fewer weddings of a form in the year: no colour in that tab (E553)
  "domain": [0.5, 2],                     // the lens's log scale, every month and form (E552)
  "nation": {"total": [int × 12], "civil": [int × 12], "religious": [int × 12]},
  "non_resident": {…same…},               // INE's «No residente»: in Spain's total, in no province (F227)
  "provinces": {"01": {…same…}, …},       // the 52 INE province codes
  "notes": {"residence", "denomination", "non_resident", "few", "saturdays": Text}   // saturdays: the months of the year with five
}
```

`check()` fails on: an interim without `months`; months of a year that is not the year of the annual figures; `days` that are not that year's; not the 52 provinces; a form
that is not twelve counts of zero or more; civil plus religious off the total in a month; provinces and
`non_resident` that do not add up to Spain in a month and form; a file over 20 kB. A NOTE gives the provinces under
`min_year` religious weddings.

Interim. `ine_matrimonios.json` keeps, beside the annual `nation`, `provinces`, `municipalities` and
`rest_of_province` of the religious weddings lens, `months` = `{"year": int, "nation": {"total", "civil", "religious": [int × 12]},
"provinces": {code: {…}}, "non_resident": {…}}` from table 77172 only (table 37645's months are not read): the latest
year in which no geography or form lacks a month, the twelve months add up to the year's `Total` row and civil plus
religious is the total in every month. A year that fails is skipped and named in `process()`'s output; with none,
`months` is null and `bodas.json` is not written. The annual figures never depend on it (F226).

### hermanados.json (lazy, Spain)

Built by `pipeline/build/spain_hermanados.py` (`COUNTRIES = ("es",)`) from `wikidata_hermanamientos` (F290) with the
`_world` and `siane` interims and world.json's size. Read by «Hermanados» (`web/js/ext/hermanados`) the first time the
lens opens; a map without the file (the US) installs nothing. About 170 kB (40 kB gzipped), plus `hermanados.en.json`
with the English names of places and countries that differ.

```jsonc
{
  "version": 1, "source": "wikidata_hermanamientos", "vintage": Text, "date": "2026-12-04",   // the query's day
  "countries": [{"name": Text, "qids": [QID…], "twinnings": n}],   // groups of current countries (E681), most
      // twinnings first; the index is the id; a disputed place's group joins its names with " / "; qids [] is «País sin
      // registrar» (no current country)
  "places": [{"name": Text|null, "county": k|-1, "country": i|-1, "xy": [x, y]|null, "in_frame": bool}],
      // a Spanish municipality: county ≥ 0, country -1, name null or the village that holds the pact («Luarca»), xy its
      // capital on the map (in the Canary inset for the islands); a place abroad: county -1, its group, xy its point
      // without the inset (km, may lie far off the map), in_frame when on the map and not under the Canary box; a
      // place abroad with a namesake among the same town's partners carries its region («Kansas City (Misuri)»)
  "towns": {"columns": ["county", "cell", "xy", "true_xy", "links"],
            "rows": [[k, cell, [x, y], [x, y]|null, [[place, start_year|null, local_name|null], …]], …]},
      // every municipality with a twinning: its capital's hex (spain_fiesta.municipality_cells) and point; true_xy, the
      // point without the inset, only for the Canaries; local_name: its own village that holds the pact
  "spain": {"towns": n, "twinnings": n, "between_spanish": n},
  "left_out": {"unknown_code": n, "unnamed": n, "itself": n, "spain_unplaced": n, "spain_other": n}
      // partners the builder left out (E680): spain_other, a partner in Spain that is neither a municipality nor a
      // settlement; spain_unplaced, a settlement with no point or outside every outline
}
```

A pair of Spanish municipalities is in both towns' `links` and once in `between_spanish` and `twinnings`; every other
link counts once, under its place's group. `twinnings` = Σ `countries[].twinnings` + `between_spanish`.

`check()` fails on: a county or cell out of range or off land; a Spanish point off the map; `true_xy` on a town that
is not Canarian (or missing on one that is); a town with no link or with the same partner twice; a start year outside
1000-2100; a Spanish pair not listed back; a place abroad with no name or group; totals that are not the sums of the
rows; countries out of order; and the anchors, thresholds that live edits do not trip: Madrid with 30 twinnings or
more, Francia first, 1,000 to 3,000 twinnings in all; a file over 200 kB. A NOTE gives the places abroad off the map,
and another any partner in Spain left out (`left_out.spain_*` above 0). A missing file is a NOTE (the source needs a
fetch).

Interim. `wikidata_hermanamientos.json`: `links` = `[{ine (5 digits), partner (QID), start (year|null), local
(QID|null), local_name (str|null), from: ["in"|"out", …]}]`, one per (municipality, partner) after E680's rules;
`places` = `{QID: {es, en, coord: [lon, lat]|null, ine, countries: [QID…], settled?: bool, region?: {es, en}}}` for
every partner named by a statement (`settled` for a partner in Spain without an INE code, `region` for a namesake);
`countries` = `{QID: {es, en}}`; `merged` = `[[ine, kept QID, merged QID…]]`, one pact recorded on a place and on one
it lies in; `counts`: `rows` of the two answers, `deprecated`, `provinces` and `other_codes` (rows too),
`ended_pairs` and `merged` (partners folded into another).
### turistas.json (lazy, Spain)

Built inside `pipeline/build/spain.py` by its helper `pipeline/build/spain_turistas.py` (`COUNTRIES = ("es",)`) from
`ine_turismo_moviles` (tables 53464 and 52048, F293). Read by «Turistas del mes» and its panel
(`web/js/ext/turistas`) the first time the panel opens; a map without the file (the US) never asks for it, and a map
without the lens `turistas` does not install the extension. About 730 kB (budget 1 MB), plus `turistas.en.json` with
the English vintage and notes. Counts and residents only: the ratio a month and tab paints is computed in
`web/js/ext/turistas/model.js` alone (A379).

```jsonc
{
  "version": 1, "source": "ine_turismo_moviles", "vintage": Text, "year": 2025, "padron_year": 2025,
  "tables": {"domestic": "https://www.ine.es/jaxiT3/Tabla.htm?t=53464", "foreign": "https://www.ine.es/jaxiT3/Tabla.htm?t=52048"},
  "days": [31, 28, …],                    // the year's months
  "easter_month": 4,                      // fiesta_days.easter(year)
  "residents": [float | null per land hex], // hex_totals' residents, one decimal; null without any (land rows, A467)
  "domestic": [[number per land hex] × 12], // trips of residents from another province: one decimal under 100, whole above
  "foreign": [[number per land hex] × 12],  // trips of foreign visitors, the same rounding; 0 where residents is null
  "nation": {"domestic": [int × 12], "foreign": [int × 12]},   // INE's national figures
  "hidden": {"domestic": [int × 12], "foreign": [int × 12]},   // nation − Σ municipalities (cells INE hides)
  "floor": 1000,                          // spain_expediciones.FLOOR: residents a municipality needs for `top`
  "domain": [lo, hi],                     // log scale for every month and tab: 1st-99th percentile, 1-2-5 steps (E690)
  "top": {"all" | "domestic" | "foreign": [[{"code", "name", "province", "residents", "domestic", "foreign",
          "cells": [int], "passage"?: "border" | "road"} × ≤5] × 12]},  // most trips per resident of the month and tab,
                                          // ties by name; `passage` for a municipality in PASSAGE (E691)
  "notes": {"interprovincial", "main_destination", "month", "phones", "hidden", "weights", "domain", "border": Text}
}
```

`check()` fails on: `residents` that are not one positive figure or null per land hex; a count on a hex without
residents; `days` that are not the year's; a component that is not twelve months of every land hex; the hexes of a month that differ
from its municipalities (`nation − hidden`) by more than 0.5 %; a `domain` that is not 0 < lo < hi; a top list longer
than five, unsorted or under the floor; the lens `turistas` off the file's twelve months by more than 0.006 on a hex;
a file over 1 MB.

Interim. `ine_turismo_moviles.json` = `{"year": 2025, "stage": {"domestic"|"foreign": [stage × 12]}, "nation": {…: [int
× 12]}, "hidden": {…: [int × 12]}, "municipalities": {code: {"domestic": [int × 12], "foreign": [int × 12]}},
"tables": {…: url}}`, from 24 raw files `{table}_{YYYYMM}.json` (one Tempus request each). A municipality with no figure
in a month has 0; one that never appears is left out (and counts 0 on the map).

## unciv.json (Spain)

Not loaded by the map: `pipeline/play.py` makes the Unciv downloads and pages from it (docs/SPAIN.md, "Unciv").
`{summary, map}`: `map` is the Unciv `TileMap` JSON, `summary` what is on it (`grid`, `terrain`, `resources`,
`starts`…). Written with `write_web`, so its texts go in Spanish and `unciv.en.json` holds the English.

`summary.horse_density` and `summary.cattle_density` are the census cut-offs (DECISIONS E61, E231),
`horse_comarcas` and `cattle_comarcas` the comarcas that pass them (heads per km² of the comarca), `cattle_comarca_tiles`
the cattle tiles those comarcas got, placed after every other resource on the tiles still free.
`summary.deer` (`pipeline/build/spain_unciv_caza.py`, DECISIONS E448): `{"times": 2.0, "spain_per_km2": 0.631,
"provinces": [INE codes, densest first], "placed": 5, "unplaced": 1}`, the provinces whose red, roe and fallow deer
hunted per km² reach `times` Spain's, and how many got a Deer tile after the livestock.
`summary.calzadas` (`pipeline/build/spain_unciv_calzadas.py`, DECISIONS E673): `{"tiles", "new_tiles", "shared",
"min_km": 5, "land_pct", "roads_pct", "km", "stretches", "longest_stretch", "texts": {"pedia"}}`, the tiles with
`min_km` or more of main Roman road that took a road, those that had none from the drove roads (`new_tiles`) and those
that did (`shared`), their share of Spain's land tiles (`land_pct`) and the share with any road (`roads_pct`).

`summary.fire_season` (`pipeline/build/spain_unciv_fire.py`, DECISIONS E95):

```
{"threshold_ha": 500, "years": [2016, 2025], "great_fires": 311,   // EFFIS fires of threshold_ha or more
 "per_season": [24, 52, …],          // great fires by season, years[0] to years[1]
 "on_spanish_tiles": 304.0,          // their shares that fall on Spain's land tiles
 "summer_share": 0.763,              // share of all EFFIS burnt area in fires that started June to September
 "seasons": 10, "fires_per_season": 30.4,
 "classes": [{"class": "Mountain", "tiles": 68, "per_tile_season": 0.0694, "weight": 228}, …],  // Mountain, Hill, Land
 "unit": 100000,                     // Spain's tiles add up to about unit: Σ weight × tiles
 "texts": {"name", "event", "pay", "burn", "pedia"}}   // Texts; English is the Events.json text and translation key
```

`classes` count each Spanish land tile once, as Unciv's filters do: `Mountain` (base terrain), `Hill` (feature, wooded
or not), `Land` (any other). The bands, brigade costs and the penalty are not stored: the module's constants and the
weights give them when the mod is packaged. The numbers above are those of the current cache.

`summary.fire_aftermath` (`spain_unciv_fire.aftermath`, DECISIONS E263), over the years both EFFIS and
`miteco_repoblaciones` cover:

```
{"years": [2016, 2024], "planting_updated": "2026-11-26", "burnt_ha": 883066,
 "replanted_ha": 101670,                                   // protective + productive; farmland afforestation apart
 "protective_ha": 41845, "productive_ha": 59825, "farmland_ha": 15426, "per_season_burnt": 98118,
 "per_year_replanted": 11297,
 "share_replanted": 0.115, "share_productive": 0.588,      // replanted ÷ burnt; productive ÷ replanted
 "odds": {"natural": 0.8849, "productive": 0.0677, "protective": 0.0474},   // the data's shares of the three choices
 "ai_weights": {"natural": 1767, "productive": 43, "protective": 0},       // unciv_events.weights_for(odds)
 "by_year": [{"year", "burnt_ha", "total_ha", "protective_ha", "productive_ha", "farmland_ha",
              "unreported": [INE codes of the communities without any figure],
              "no_split": [INE codes of those without first and second planting apart], "rows_minus_total"?: {…},
              "provinces_with_figure": 27}, …],                 // of "provinces" (50): the page's last column
 "provinces": 50,
 "texts": {"name", "event", "productive", "protective", "natural", "ready", "forest_name", "forest_event", "cut",
           "enjoy", "pedia"}}
```

`summary.fiesta_chain` (`spain_unciv_fiestas.chain`, DECISIONS E262):

```
{"regional": 1162, "communities": 15, "without": ["balears", "euskadi", "ceuta", "melilla"],
 "regional_with_state": 120, "national": 164, "international": 90, "state": 254,
 "municipalities": 8132, "municipalities_with_regional": 929, "q": 0.1142,
 "success_pct": {"national": 10, "international": 35},     // round(100 × 120/1162), round(100 × 90/254)
 "promotions": {"n": 8, "min_years": 6, "max_years": 25},
 "texts": {"entry_name", "entry", "apply_regional", "keep_local", "national_name", "national", "submit", "wait",
           "international_name", "international", "ruling_name", "ruling", "granted_national",
           "granted_international", "refused", "again", "pedia", "culture_1", "culture_2", "culture_3"}}
```

Both are computed from interim on every build; the numbers above are those of the current cache. The chances by city
count, delays, culture and the gold of each application by rung and era span (`spain_unciv_fiestas.GOLD`, DECISIONS
E367) are the modules' constants. The mod's `TileResources.json` adds eleven hidden stockpiles
(DECISIONS A89): `Fire aftermath due`, `Replanting due`, `Replanting kind`, `Fiesta rung`, `Fiesta rung since`,
`Fiesta ruling due`, `Drought due`, `Drought over`, `Drought protected`, `Desalination reserve`, `Drought rogation`.
E367) are the modules' constants. The mod's `TileResources.json` adds twelve hidden stockpiles
(DECISIONS A89): `Fire aftermath due`, `Replanting due`, `Replanting kind`, `Fiesta rung`, `Fiesta rung since`,
`Fiesta ruling due`, `Drought due`, `Drought over`, `Drought protected`, `Desalination reserve`, `Blackout due`,
`Blackout over`.

`summary.drought` (`spain_unciv_drought.season`, DECISIONS A153, E419, A228, E528), from `escasez.json` and the
interim `inpro_rogativas`:

```
{"first_year": "2019-10", "last_year": "2026-09", "years": 7, "units": 128,
 "spain_rate": 0.359, "one_in": 3,            // Spain's share of years in alert or emergency, per hex with a unit
 "no_unit_tiles": 111,                         // Spanish land tiles without a unit
 "classes": [{"terrain": "Plains", "tiles": 786, "weight": 383}, …],   // per mille, mean of Spain's tiles
 "scale": 1000,
 "texts": {"name", "event", "dam", "dam_effect", "plant", "plant_effect", "wait", "wait_effect", "trust",
           "trust_effect", "drought_name", "drought_event", "held", "held_effect", "plant_held",
           "plant_held_effect", "hit", "hit_effect", "pedia", "rogation", "rogation_spend", "rogation_rain", "rain",
           "rain_effect", "dry", "dry_effect", "pedia_rogation", "pay_<gold>", "culture_<culture>"},
 "rogation": {"records": 2824, "places": 79,   // INPRO's records in Spain (spain_unciv_drought.rogations)
              "first_year": 1333, "last_year": 1949,
              "excluded": {"Carcassonne": 2},  // EXCLUDE: points that fall in Spain by an error of the source
              "outside": 710,                  // records abroad (Europe, the Americas, the Philippines)
              "top": [{"place": "Murcia", "province": "Murcia", "records": 451}, …],   // the ten with most
              "rain_pct": 33, "costs": [[null, "Medieval era", 10], …]}}   // conventions (E528)
```

Interim `inpro_rogativas` (DECISIONS F214): `{"records": [{"year", "month"|null, "day"|null, "cause", "place", "lon",
"lat", "reliability", "source_type"}], "skipped", "file", "sha256", "doi", "paper_doi", "vintage"}`, one record per row
of INPRO's CSV, every country; `skipped` counts rows without a year or coordinates (none in version 1).
`summary.cortes` (`spain_unciv_cortes.season`, DECISIONS A285, E586), from `cortes.json` and the nations:

```
{"spain_h": 0.697,                             // Spain's TIEPI of the distributors' own faults, mean of cortes.json's
                                               // mean years (force majeure, third parties, transmission left out)
 "base_pct": 4, "countdown": 5, "penalty_pct": -25, "penalty_turns": 5, "mean": {"from": 2017, "to": 2021},
 "communities": [{"code": "12", "name": "Galicia", "own_h": 0.812, "ratio": 1.16, "chance": 5}, …],
                                               // the 17 community nations; chance = round(4 × ratio) within 1-10
 "texts": {"name", "event", "schedule", "schedule_effect", "wait", "wait_effect", "blackout_name", "blackout_event",
           "repair", "repair_effect", "pedia", "pay_<gold>"}}
```

The alerts by community (`pipeline/build/spain_unciv_alerts.py`, DECISIONS A310-A313) share `communities`: the 17
community nations, each `{"code", "name", <figure>, "ratio", "chance"}`, the ratio to Spain rounded to two decimals and
the chance `clip(round(base × ratio), min, max)` worked out from it; a community without a figure has `null` and chance
0. `summary.strikes` (`spain_unciv_huelgas.summary`, A311), from `huelgas.json`: `{"years": [2019, 2025], "spain_rate":
34.8, "base": 3, "min": 1, "max": 8, "era": "Industrial era", "penalty_pct": -15, "penalty_turns": 3, "communities":
[… "rate" (strike days per 1,000 employees) …], "texts": {"name", "event", "negotiate", "negotiate_effect", "hold",
"hold_effect", "pedia", "source", "pay_<gold>"}}`. `summary.earthquakes` (`spain_unciv_sismo.summary`, A312), from
`sismo.json`: `{"spain_pga": 59.7 (thousandths of g), "every": 5, "base": 5, "min": 0, "max": 15, "penalties": {"fast":
[-10, 2], "slow": [-25, 5]}, "building": {"name": Text, "tech": "Steel", "maintenance": 1, "cost_standard": 160,
"pedia": [Text]}, "example": {"id", "date", "int"}, "communities": [… "pga" …], "texts": {"name", "event", "fast",
"fast_effect", "slow", "slow_effect", "pedia", "source", "pay_<gold>"}}`. `summary.coastal_storms`
(`spain_unciv_temporal.summary`, A313), from `avisos.json` and `world.json`: `{"years": [2019, 2025], "zones": 51,
"spain_days": 10.7, "base": 2, "max": 6, "penalty_pct": -25, "turns": 3, "communities": [… "days", "zones" …],
"texts": {"name", "event", "moor", "moor_effect", "pedia", "source"}}`.

`summary.renewables` (`spain_unciv_renovables`, A314), from the lenses `wind_speed` and `solar_ghi` and `parque.json`:
`{"wind" | "sun": {"times": 1.25 | 1.1, "spain_mean", "cutoff", "above" (tiles at or over the cut-off),
"dropped_by_zoning" (of those, half or more of their zoned points in «máxima»), "tiles" (placed), "max_zoned": 0.5,
"tech", "zoning_spain_pct", "resource": Text, "improvement": Text, "pedia": [Text]}}`. `summary.spas`
(`spain_unciv_balnearios`, A314), from `balnearios.json`: `{"boe", "published", "spas": 76, "placed", "joined" (next to
one already placed), "unplaced", "tech": "Construction", "resource": Text, "improvement": Text, "pedia": [Text]}`.

`summary.great_people` (`spain_unciv_personajes.summary`; the rules are in A315), from the interim
`wikidata_personajes` (its `people[].prizes` and `people[].birthplaces[].community`, the INE code of the one community
the birthplace's P131 chain reaches, or null) and `personajes.json`: `{"vintage": "2026-11-27", "min_names": 10,
"groups": [{"group": "Scientist" | "Engineer" | "Artist" | "Merchant" | "Prophet", "categories": [lens category ids]}],
"people": [[name, group, community code | null, QID]] (one row per name, in the lens order; the code when that
community's own list takes the name), "counts": {community code: {group: names born there}}, "spain_only": {"several",
"none"} (names in Spain's list only: birthplaces in two communities, or one in none), "left_out": {"alive",
"excluded_kinds", "other_categories", "not_canonized", "same_name"}, "texts": {"spain", "community", "list_of", "rule",
"prophet", "spain_rule", "own_rule", "source"} (Text templates)}`. The lists are derived in `pipeline/play.py`
(`spain_unciv_personajes.lists`), never stored twice.

Interim `miteco_repoblaciones` (DECISIONS F109): `{"updated": "2025-07-10", "years": {"2016": {"protective_ha",
"productive_ha", "farmland_ha", "total_ha", "replacement_ha", "unreported": [INE community codes], "no_total": [INE
community codes], "notes": [the sheet's notes], "rows_minus_total"?: {column: ha}}}}`, 2005-2022, the TOTAL row's figures (None for no figure; `farmland_ha` is None before 2014);
`rows_minus_total` only in the years of `EXPLAINED`. Interim `fiestas_interes_turistico` also has `promotions`:
Interim `miteco_repoblaciones` (DECISIONS A276, F238): `{"updated": "2026-11-26", "updated_by_year": {"2016":
"2023-03-29", …}, "years": {"2016": {"protective_ha", "productive_ha", "farmland_ha", "total_ha", "second_ha",
"first_ha", "replacement_ha", "replacement_forest_ha", "unreported": [INE community codes], "unreported_provinces":
[INE province codes], "no_split": [INE community codes], "notes": [the sheet's notes], "rows_minus_total"?: {column:
ha}, "row_total_off"?: {"<INE province>": ha}}, …}, "provinces": {"2016": {"<INE province>": {"protective_ha",
"productive_ha", "farmland_ha", "total_ha", "second_ha", "first_ha", "replacement_ha", "replacement_forest_ha"} |
null, …}, …}}`, 2016-2024. `replacement_ha` is the marras table's total, `replacement_forest_ha` its protective plus
productive columns (without the marras on farmland afforestation).
Spain's figures are the sums of the province rows; `second_ha` and `first_ha` sum the provinces with the split, and
`no_split` names the communities of those without it (País Vasco 2024). A province is null for an empty planting row
and no marras figure, absent when it has no row; one with only a marras row has the planting keys null.
`unreported` lists the communities with no province with a planting figure (Ceuta and Melilla never),
`unreported_provinces` every province without one (no row, an empty row or marras only). `rows_minus_total` only in
the years of `EXPLAINED` (2020, 2023); `row_total_off` only for the rows of `ROWS_EXPLAINED` (2021 Asturias, whose
total is 1,133.28 ha more than its parts). Interim `fiestas_interes_turistico` also has `promotions`:
`[{name, national_year, international_year}]`.

`summary.buildable_wonders` (`pipeline/build/spain_unciv_wonders.py`, DECISIONS E259-E261), one entry per monument,
Unciv's own Alhambra last:

```
[{"qid": "Q33200", "name": Text,     // English is the Buildings.json key and the translation key
  "base": false,                     // true for the Alhambra: Unciv's own wonder, only the home bonus
  "municipality": "Córdoba",         // the SIANE municipality holding the Wikidata point
  "community": "01", "nation": "Andalucía",       // its community and that community's Unciv nation
  "inception": {"year": 786, "precision": 9},     // Wikidata P571: 7 century, 9 year, 11 day
  "date": Text,                      // "786"; a century as "siglo IX" / "9th century"
  "model": Text, "era": Text,        // the Civ V wonder copied and its era; English is Unciv's key
  "cost_standard": 300,              // at Standard speed
  "texts": {"pedia": [Text]}}, …]    // the Civilopedia lines, none for the Alhambra
```

`summary.crop_resources` gives, for each census crop resource (Wheat, Cotton and the mod's Olives), the cut-off
`times` and the `comarcas` that pass it (E154, E428). `summary.olive_mill` (`pipeline/build/spain_unciv_almazara.py`,
E428): `{"campaign": "2024/25", "oil_t": 1421096.8, "top_province": "23", "top_oil_t": 563094.0,
"olive_times": 4.0, "tech": "Calendar", "texts": {"pedia": [Text]}}`, the mill's Civilopedia lines (English is the
Buildings.json text and the translation key).

`summary.replant` (`pipeline/build/spain_unciv_repoblar.py`, E577), over the years of the lens `repoblacion`:
`{"name": Text, "years": [2016, 2024], "second_ha": 61123, "first_ha": 38432, "planted_ha": 101670,
"replacement_ha": 12054, "turns": 10, "tech": "Mining", "terrains": ["Plains", "Grassland", "Tundra", "Hill"],
"pedia": [Text]}`: MITECO's sums of second and first planting (the provinces with the split), of protective plus
productive planting (the lens's and the aftermath's base) and of reposición de marras on protective and productive
planting (`replacement_forest_ha`), rounded; the improvement's Civilopedia lines (English is
the TileImprovements.json text and the translation key). The mod's `jsons/TileImprovements.json` holds that one
improvement, and `Images/ImprovementIcons/Replant forest.png` its icon.

`summary.wellbeing` (DECISIONS E227): `{"year": 2025, "table": 74726, "spain": 0.716, "communities": {code: {"name",
"share", "margin", "compare"}}, "above": [codes]}` for the 17 major nations (`compare` against the rest of Spain, as
the lens); `above` may be empty, and the page and README then say so; a nation in `above` also has
`"wellbeing": {"share", "margin", "spain", "year"}` and the unique `[+1 Happiness] [in all cities]`.

`summary.invention` (DECISIONS E581): `{"years": [2024, 2025], "spain_rate": 7.79, "communities": {code: {"name",
"rate", "lower"}}, "above": [codes]}` for the 17 major nations, copied from `patentes.json` `trait` (the rule runs only
in `spain_patentes.trait`); `above` may be empty, and the page and README then say so; a nation in `above` also has
`"invention": {"rate", "lower", "spain", "years"}` and the unique `[+10]% [Science] [in all cities]`. A nation with more
than one trait lists their words in its unique's name («Tierra de caballos, de bienestar y de inventiva»).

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
* `app/data.js`: `loadData(name)` fetches `data/<name>.json` and, when the chosen language is not the data's, lays
  `data/<name>.<lang>.json` over it (`overlay(data, patch)`); `app/country.js` picks the language (`pickLang`) and
  `switchLang(lang)` remembers it, puts it in the hash and reloads.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors`,
`layers` (roads, rail, forts, ports, airports, wonders and trade routes), `lang` (the language switch of a country in
several languages, with the `lang` hash key) and `game` (the daily game "Adivina el hexágono", mode `game`, hash key
`juego`, only where the page settings say `game: true`; its rules, pool and clues are in `ext/game/puzzle.js`, which
also reads `personajes`, `wonders`, `resources` and `infrastructure` through `app.loadData` when the site has them;
its second tab is the province album, `ext/game/album.js` and `albumPanel.js`, shown when `states.json` lists the same provinces as `world.json` in the same order (same `fips` at each
index) and every one has `community`.
The game keeps its state in one `localStorage` object (its logbook in another, `<product>.diario`, described with the
expeditions' hooks below), `<product>.game`: `{today: {day, cell, mode, level, guesses, clues}, mode, stats:
{played, won, streak, best, lastDay, lastWin}, album: {"18": [1], "15": [3, 1127]}}`, where `album` maps an INE province
code to the sorted puzzle days won for a hex of that province, `today.mode` is the mode of today's game (`normal`,
`flat` or `one`, `ext/game/modes.js`, fixed at the first guess or clue bought) and the top-level `mode` the one last chosen, the
default while `stats.won` still unlocks it, `today.level` the level of today's game (1 or 2, `ext/game/levels.js`, fixed
when today's game is created from the streak it starts with; a saved game without it is level 1; DECISIONS A340,
E650), and `reto` the last earlier day played again from `#juego=d<N>`, shaped as `today` (Normal, level 1; read only
while it is for the same day and hex; DECISIONS A451); it is cleaned on every read and written over a fresh read
(DECISIONS E82, E245)). Where the site has `camino.json`, the same object keeps `camino: {start: day | null, stamps: [day…], end: day
| null, trips: [{start, end}]}`, the Camino tab's pilgrimage (`ext/game/camino.js`, hash value `#juego=camino`;
DECISIONS A146, E407): the puzzle days won since `start`, one a stage, at most 33, `end` the 33rd, and `trips` the
pilgrimages finished before, cleaned and written the same way. The other extensions are `fiestas`
(the fiesta calendar, only where the data has `fiestas.json`: lens `fiestas_mes`, mode `fiestas`, hash key `mes`, e.g.
`#lens=fiestas_mes&mes=8`, or `#mes=8` alone; the fiesta rules are in `ext/fiestas/calendar.js`), `sun` (the sun lens "Sol y reloj",
only where the page settings say `sunset: true`: lens `atardecer`, mode `sun`, hash keys `dia`, `sol` and `reloj`,
e.g. `#lens=atardecer&dia=2026-06-21&sol=puesta`, which is also the state of the quick pick «Cenar con luz»: the sunset
on 21 June, whose note adds Fisterra against Maó, the end of civil twilight and the year's latest sunset; `reloj` names
an imagined clock of «¿Y si cambiamos la hora?» (`londres`, `verano`, `invierno`, `londres-verano`,
`londres-invierno`; the official clock writes no key and an unknown value is ignored); the sun and Spain's clocks are
in `ext/sun/solar.js`, the six clocks and the January count in `ext/sun/clock.js`), `explore` (the fog of war "España por
descubrir", map toggle `explore`, only where the page settings have `explore`: `{groups: [{name, regions: [fips]}]}`,
the groups its progress panel counts by; the explored set, its storage and the reveal radius are in
`ext/explore/model.js`, the clouds in `ext/explore/fog.js`; the minimap shows them through `app.minimap.setCover`),
`ahora` («España ahora», only where the page settings say `sunset: true`: map toggle `ahora`, e.g. `#layers=…,ahora`;
overlay `ahora-night` at z −14, under the eclipse shadow and the explore fog, left out of shared images; a card in the
top-left column `#map-cards` it shares with the explore panel, `ext/mapCards.js`; the Sun, the night codes, the
fiestas of today and the card's sentences are in `ext/ahora/model.js`, the canvas of hexes in `ext/hexCanvas.js`, shared
with the eclipse shadow; it reads `fiestas.json` and `eclipses.json` the first time it turns on),
`embalses` (the reservoirs week by week, only where the data has `embalses.json`: lens `embalses`, mode `embalses`,
static layer `reservoirs`, hash keys `semana` and `embalse` (a reservoir's `name`), e.g.
`#lens=embalses&semana=1995-11-07&embalse=Alcántara`; the series rules are in `ext/embalses/series.js`),
`aire` (air pollution at the measuring stations, only where the data has `aire.json`: lenses `aire_no2`, `aire_pm25`,
`aire_o3`, mode `aire`, static layer `air_stations` (z 69; `over_banners` from a hex radius of 14 px, with the overlay
`air_stations_over` at z 110 that then draws the marks under a banner over it), hash key `tipo` (`fondo`, `trafico`, `industrial`; all
stations when absent), e.g. `#lens=aire_no2&tipo=fondo`; the station rules are in `ext/aire/stations.js`),
`chimeneas` (the releases to air declared to PRTR-España, only where the data has `chimeneas.json`: lenses
`chimeneas_co2`, `chimeneas_nox`, `chimeneas_sox`, `chimeneas_pm10`, `chimeneas_nh3`, `chimeneas_ch4`, mode `chimeneas`,
static layer `chimneys` (z 69, `over_banners` and the overlay `chimneys_over` as `air_stations`), hash key `sector` (`1`
to `9`; every sector when absent), e.g. `#lens=chimeneas_co2&sector=1`; the rules are in `ext/chimeneas/facilities.js`),
`aguas` (the official class of every bathing-water point, only where the data has `aguas.json`: lens `aguas_bano`
after the chimney lenses, mode `aguas`, static layer `bathing_points` (z 69, `over_banners` and the overlay
`bathing_points_over` as `air_stations`), hash key `agua` (`mar`, `interior`; every point when absent), e.g.
`#lens=aguas_bano&agua=mar`; the rules are in `ext/aguas/model.js`; it also gives «¿A cuánto la playa?» its nearest
excellent sea water),
`covid` (COVID-19 by province week by week, only where the data has `covid.json`: lenses `covid_casos`, `covid_hosp`,
`covid_def`, mode `covid`, hash key `semana` shared with `embalses` through `ext/week.js` and read only when the link's
lens is one of the three, e.g. `#lens=covid_hosp&semana=2020-03-23`; the series rules are in `ext/covid/series.js`),
`clima` (the climate of the month, only where the data has `clima.json`: lenses `clima_temp`, `clima_lluvia`,
`clima_heladas`, `clima_noches`, `clima_sol`, mode `clima`, e.g. `#lens=clima_temp&mes=1`; the values are in
`ext/clima/season.js`, the Walter-Lieth diagram in `ext/clima/walter.js`; where the data also has `clima_futuro.json`,
hash keys `clima_horizonte` and `escenario` and static layer `clima-hatch` (z 87), e.g.
`#lens=clima_temp&mes=7&clima_horizonte=2041-2070&escenario=ssp245` (an older link's `horizonte=2041-2070` still opens
it, A475), with the projection's rules in `ext/clima/future.js`) and `transit` (hours to Madrid by train, only where the data has
`transit.json`: lens `rail_madrid` with `hides_layers: ["rail"]`, static layers `transit-lines` (z 56) and
`transit-stations` (z 69, above the landmark layers so its dots win the hit), both with a `click` that shows the
tooltip on a touch or pen tap, e.g. `#lens=rail_madrid`; with `primer_ultimo.json`, loaded with `transit.json`, a
station's tooltip gives its first and last train, and the lens description ends with its rule; the rules without
canvas are in `ext/transit/model.js`), `traffic` (road traffic, only where the data has `traffic.json`: lenses `road_traffic` and `road_trucks` with
`hides_layers: ["roads"]` and a `tip(cell)` that lists the hex's stretches, static layer `traffic-lines` (z 55, the slot
of the roads it hides) with a tap `click`, e.g. `#lens=road_trucks`; the rules without canvas are in
`ext/traffic/model.js`; both network layers share the link index and hit of `ext/layers/links.js` and the tap `tapShows` of `ui/tooltip.js`) and `timeline` (great people
through time, only where the data has `personajes.json` and both great people lenses: lenses `great_people_year` and
`great_people_year_kind`, overlay `timeline-dots`, mode `timeline`, hash key `anio` with the year as people write it,
a minus for BC and no year 0, e.g. `#lens=great_people_year&anio=1000` or `anio=-201` (201 BC); no `anio`, or one
that is not a year, opens at `timeline.until`; the year rules are in `ext/timeline/lifespan.js`) and `migration`
(migration, only where the data has `migration.json`: lenses `migration_internal`, `migration_abroad` and
`migration_flows`, mode `migracion`, static layer `migration-arcs` (z 85, no hit), hash keys `prov` (an INE province
code) and `flujo` (`llegan`, `salen` or `saldo`), e.g. `#lens=migration_flows&prov=42&flujo=salen`; while the mode is
open a map click chooses the province; the rules without canvas are in `ext/migration/model.js`).
that is not a year, opens at `timeline.until`; the year rules are in `ext/timeline/lifespan.js`) and `trabajo`
(registered unemployment and affiliations month by month, only where the data has `trabajo.json`: the lenses
`registered_unemployment` and `affiliates` of lenses.json, mode `trabajo`, hash key `periodo` with the month as
`YYYY-MM`, e.g. `#lens=registered_unemployment&periodo=2013-02`, left out on the latest month; one of the lenses
without `periodo`, or with a value that is not a month of the series, opens the panel on the latest; the month rules are in `ext/trabajo/series.js`).
that is not a year, opens at `timeline.until`; the year rules are in `ext/timeline/lifespan.js`) and `elecciones` (the
general elections, only where the data has `elecciones.json` and the three election lenses: mode `elecciones`, hash key
`eleccion` with the election's month, e.g. `#lens=elecciones&eleccion=1982-10`; no key, or one that is not an election,
opens the latest, and closing the panel puts the latest back; with the vote lens `voto`, hash key `partido` with the
option's key, e.g. `#lens=voto&eleccion=1982-10&partido=bloc:izquierda`, left out for the election's most voted list;
the rules are in `ext/elecciones/model.js`).
`avisos` (AEMET's orange and red warnings by zone and year, only where the data has `avisos.json`: lens `avisos`
after `aire_o3` (or `embalses`, or `wildfires`), mode `avisos`, hash keys `avisos_anio`, `fenomeno` and `nivel`, e.g.
`#lens=avisos&avisos_anio=2024&fenomeno=lluvias&nivel=rojo`, each left out at its default (the file's
`default_year`, `todos`, `naranja`); a value the file does not have is ignored; the rules are in `ext/avisos/model.js`).
`calor` (deaths MoMo attributes to heat by province and day, only where the data has `calor.json`: lens `calor` after
`avisos` (or `embalses`), mode `calor`, hash key `calor_dia`, e.g. `#lens=calor&calor_dia=2022-07-19`; the last day
of the data, where the panel opens, is not written, and a day outside the summers is ignored; the day controls are `ext/week.js`'s; the rules are in
`ext/calor/model.js`; the warnings panel links here under its «calor» chip),
`mudarte` («¿Dónde te mudarías?», only where the data has `mudarte.json`: lens `mudarte` after `urgent_care`, its values
the score of each area on its footprint (an area's own hex over a neighbour's footprint), mode `mudarte`, hash key
`mudarte` with one token per chosen criterion, `<id>`, `-` for «less», and the weight 1-3, joined by `.` in the file's
order, e.g. `#lens=mudarte&mudarte=invierno2.alquiler-3`; unknown ids, bad tokens and repeated ids are dropped and the
link rewritten; `mudarte=` alone opens the panel; the key is written only while the panel is open and something is
chosen; the scoring is in `ext/mudarte/model.js`).
`rutas` (driving times, only where the data has `rutas.json`: lens `coche` after `rail_madrid` (or `hospital`), mode
`ruta` (the panel «De A a B»), static layer `rutas-linea` (z 85, no hit, `sig` the open tab, the two ends and whether the
route is drawn; a game's pair while its tab is open), hash keys `desde` and `hasta` (the INE code of a
municipality whose capital is a departure point, or `h<cell>`), e.g. `#lens=coche&desde=28079&hasta=46250`; `desde` is
left out at Madrid, a value the file does not have is ignored; while the mode is open a map click sets the destination,
or the departure after «Elegir en el mapa», and a click on a city does the same (`click_city`); the game never
changes the ends, the lens or the link, and hides the lens's times while a pair waits for its answer; the rules without
canvas are in `ext/rutas/model.js`).
With `tren_coche.json` the panel loads it beside `rutas.json`, adds the train under the car (`ext/trenCoche/model.js`
`trainFor`) with its credit and, in a fold, the formula that adds up the time, and a third tab, «¿Tren o coche?»,
whose open question hides the lens's times too.
With `ida_vuelta.json` too (loaded beside `tren_coche.json` through `trenCoche/model.js` `loadOnce`), the train row
says after its verdict whether a day trip there and back works (`ext/trenCoche/idaVuelta.js` `dayTrip`), with the
exact times in the same fold.
`trenCoche` («¿Tren o coche?», only where the data has `tren_coche.json` and `rutas.json`: lens `tren_coche` after
`coche`, no panel of its own, `touch_details`, a `tip(cell)` with both times, the train's station and where the car
leaves from; `keeps_city_clicks`, so City View stands aside; a click on a hex with a value, a city's too, opens
`#lens=coche&desde=h<cell>&hasta=28079`; the file loads the first time the lens opens and the lens repaints once, e.g. `#lens=tren_coche`).
`playa` («¿A cuánto la playa?», only where the data has `playa.json`: lens `playa_km` after `atardecer`, no
panel, `touch_details`, a `tip(cell)` with the nearest shore's municipality or country and the drive
from the hex's departure point to Spain's coast, and, where the data also has `aguas.json`, the nearest sea point
classed excellent, e.g. `#lens=playa_km`; the files load the first time the lens opens and the lens repaints once).
`eclipses` («Eclipses de Sol», only where the data has `eclipses.json`: lens `eclipses` added after `playa_km`, mode
`eclipses` with the left dock (`lensPanel`), hash keys `eclipse` (the date), `eclipse_ver` (`tapado`, `duracion`,
`hora`) and `eclipse_hora` (the moment on the peninsula's clock, `HH:MM:SS`), e.g.
`#lens=eclipses&eclipse=2027-08-02&eclipse_ver=duracion&eclipse_hora=10:47:30`; the file loads when the panel first
opens; an eclipse or view change sets the lens's values and calls `refreshLens()` once, a moment only repaints the
overlay `eclipse-shadow` (z −12, `registerOverlay`) while the panel is open; the clocks come from `ext/sun/solar.js`,
the play control from `ext/playback.js`, the rules without canvas are in `ext/eclipses/model.js` and the pixel
painting in `ext/eclipses/shadow.js`; DECISIONS A171).
`cazador` («Cazador y presa», only where the data has `cazador_presa.json`: mode `cazador` (lensPanel) opened by
the three harvest lenses of `lenses.json` and its own `conejo_atlas`, `corzo_atlas`, `jabali_atlas`, which are not in
the picker and take no quick slot (a mode's lenses never do), e.g. `#lens=conejo_atlas`; `lynx` and `wolf` have buttons in it and keep it
open (`keeps`) but never open it, so a game request or an advisor that puts the wolf on keeps its own mode; the file
and the wolf's lazy values load the first time the panel opens and the atlas lenses repaint once; the rules without DOM,
the predator-prey overlap among them, are in `ext/cazador/model.js`; a line and a button point to
`choques_animales` when the map has it, and leave the panel).
`choques` («Accidentes con animales», only where the data has `choques_animales.json`: adds the lens `choques_animales` after
`caza_jabali` (`addLens`) and the mode `choques` (lensPanel) it opens; the file loads the first time; a filter (animal,
month, hour) replaces the lens's `values` and `domain` and calls `refreshLens()` once, with no overlay; a click on a land
hex picks its province for the strips (a `mapclick` handler and the tooltip's click line, `setClickHint`);
`#lens=choques_animales&choque_animal=jabali&choque_mes=11&choque_hora=20`; the rules without DOM are in
`ext/choques/model.js`; DECISIONS A391-A393).
`vuelta` («Desde tu última visita», only where the data has `vuelta.json` and `localStorage` works: a floating card,
`.float-card.vt-card`, top right on desktop and first in `#lens-area` on phones, with one sentence per series that moved since the
record `<product>.vuelta` (reservoirs, AEMET warnings, Padrón), each with a closed «Ficha»; a sentence flies to its
basin, zone or municipality, and the first two put on their lens (`#lens=embalses&semana=…`, `#lens=avisos&avisos_anio=…`);
it opens by itself on a plain visit once «Por dónde empezar» is closed and some line has news (`model.js` `hasNews`), a
link with a view (`model.js` `linkHasView`: any hash key but `lang` and the camera `at`) neither opens it nor rewrites
the record, the help action opens it at any time; mode `vuelta` takes the next `mapclick` as the visitor's municipality (a banner's `ev.city.id`, a hex's only
municipality, or a list when vuelta_padron.json puts several main towns in the hex) or a name typed in the card; Esc,
✕, «Seguir» and the expedition button close it, and closing writes the record; on a phone a sentence whose lens has its
own sheet hides the card until that lens goes, writing nothing; no hash key: the card is personal; the rules without DOM are in
`ext/vuelta/model.js`).
`app/flyToCells.js` is the helper the fiesta calendar, the timeline and a lens's `fly_to` list use: highlight some hexes and fit them in
the view.
that is not a year, opens at `timeline.until`; the year rules are in `ext/timeline/lifespan.js`) and `novedades`
(what changed in the data, only where the data has `novedades.json`: top-bar button `btn-novedades` with a dot while
the build has items this browser has not opened, mode `novedades` in the left dock, hash key `novedades`: `1` opens the
feed, an item id opens it on that item, e.g. `#novedades=padron-2025`; a click on an item or line flies to its
`cells`/`states` and puts on its `lens`, an item's `open` sets those hash keys, `#lens=embalses&semana=2026-11-24`
(from its headline and its button), and a headline with neither is plain text. It keeps `<product>.novedades` in
`localStorage`, `{seen: [item ids]}`, only ids the file still has; a first visit stores the ids there are and shows no
dot or badge, and without storage there is no dot. The rules without DOM are in `ext/novedades/model.js`) and
`expedicion` (one finding per click, only where the data has `expediciones.json`: top-bar button `btn-expedicion`
«Expedición {n}», labelled, with a copy in the lens dock on phones; a click deals the next card, puts its lens on with
`app.setLens(id, {remember: false})` (so it takes no quick-lens slot) or takes off the one the previous card put on,
flies to its place, pins a small place above the city banners (an overlay at z 110), emits `reveal` with `{cell}` once the camera stops, and skips a card
for which `app.game.spoils(cells)` is true; hash key `expedicion`, e.g. `#expedicion=12`, opens that card without
touching the counter `<product>.expedicion` = `{n}` in `localStorage`. The rules without DOM are in
`ext/expedicion/model.js`. While «España por descubrir» is on, the chronicler deals instead (`ext/expedicion/cronista.js`,
DECISIONS A142, E397-E400): the button reads «Expedición» with no number, each click picks a card from the fog at that
moment, the kicker reads «Expedición · la elige el cronista» (no number) and a line `p.xp-why` under the finding says
why when the fixed order would have dealt another card; the hash carries `n`, the card's first place in the fixed
order, so its link opens the same card for anyone, without that line (with the chronicler's kicker in the browser
whose log has the card). The fixed counter is not touched by the chronicler, and with the fog off it skips the cards
the chronicler dealt in its open laps while it is in the fixed lap of `at`, and a card in the province of the one on
screen; the chronicler keeps its own log,
`<product>.cronista` = `{v: 2, laps: {kind: lap}, k, p, dealt: [card keys], at: {card key: n}, lenses: [lens ids]}` (`laps` each kind's
lap, absent for 0, one up when that kind starts again; `k` its expeditions, which pick the slot of `pattern`; `p` the
province of its last card, -1 for none; `dealt` the cards of each kind's current lap, a card key being `lens:<id>`,
`wonder:<id>` or `novedad:<id>:<line>`; `at` the fixed counter when each of them was dealt; `lenses` every lens that has been on the map, from the `lens` event), merged
with what another tab stored and kept in memory when storage refuses). Three hooks serve it: `ext/explore` clears the fog around a
`reveal` event's cell, with the toggle off too (DECISIONS A453; the game's guesses and request tries send it as well),
and sets `app.explore = {on(), fog(), explored()}` (`fog()`: `[{explored, total}]` of land hexes per `world.json`
province while the toggle is on, `null` while it is off; `explored()`: the share explored as the panel rounds it,
`{x, d}`) with an `explore` event `{on}` when the toggle changes; and `ext/game` sets `app.game = {spoils(cells), log(entry), memory(key, doc), visited(key)}`; `log` is the
game's logbook hook (below), and `memory` and `visited` are what the advisors' voice strip asks (below).
The game's «Diario» / "Logbook" tab keeps a second `localStorage` object, `<product>.diario` = `{v: 1, entries: [...]}`
(`ext/game/diary.js`, DECISIONS A140), ids and numbers only: `{k: "hex", day, cell, fips, muni, won, tries, best
(whole km), points, clues, mode, level}` when the hex of the day is over (`level` is absent in entries written before
the levels and then means 1; `tries` is checked against that level's tries), `{k: "req", day, id, conds: [condition ids], asker
(advisor id), won, tries, cell (the winning try, or -1), fips, muni}` when the request is over, and `{k: "xp", day, n,
from, kind (lens, wonder or novedad), id (the card's), line (a novedad's line, or null), fp}` for each expedition sent,
`{k: "pt", day, cells, fips, munis, gov, won}` when a daily «Tres ciudades» game is over (DECISIONS A343: `cells` the
founding hex of each city in founding order, one to three; `fips` and `munis` one code or null per cell, added by `log`;
`gov` the advisor of `ext/game/partidaBase.js` `ADVISORS` the game was handed to, or null; `won` the Heritage
victory),
where `fp` is `ext/expedicion/model.js` `cardPrint(card)`, the card's `cell|value|units[0]`: the tab shows a finding
only while card `n` of the deck has the same kind, id, line and `fp`. A card the chronicler dealt adds `cronista: true`
and has `from` = `n` (the fixed counter did not move): its button reads «Expedición del cronista», with no number, and
only the other expeditions say where the undated ones end.
`fips` and `muni` are the INE codes of the cell's province (null off the album) and municipality (world.json
`counties[].geoid`), added by `log`; a lost request has both null. `from` is the number the button showed, below `n`
when cards that would spoil today's hex were skipped. `day` is the game's day number (`web/js/day.js`; `dateOfDay(n)`
is its inverse). An entry is known by `hex:day`, `req:day`, `pt:day` or `xp:n` and the first one logged stays, so logging it
again changes nothing; `log` reads what is stored, merges, sorts and writes, keeping what another tab logged. Entries
of kinds this version does not know (a later version's) are kept as they are when it writes, up to 2000 characters of
JSON each and 1000 in all, and ignored when it reads; a stored document with `v` above 1 is never written over (`log`
returns false). At most 1000 entries of each known kind are kept, the oldest dropped. What the album holds (new provinces, complete communities,
modes, streaks) is worked out on every read and never stored here.
The advisors remember the logbook (DECISIONS A344): `app.game.memory(key, doc)` → Promise of `{kind (req, gov, hex,
pt or away), text, sentences, exact: [lines], source, place ({name, cells|states} or null), lineId (the line of `doc`
the strip opens on, or null), day, date}` or null, worked out by `ext/game/memoria.js` for the advisor `key` and its
voice file `doc` (null unless `doc.advisor === key`, and null without loading that module when the logbook is empty and
the panel was never opened before). `app.game.visited(key)` (`ext/game/visits.js`) notes the panel's opening in a third
`localStorage` object, `<product>.consejeros` = `{v: 1, seen: {key: day}, before: {key: day}}`: the last day each
panel was opened and the one before it (A345). Without storage both give nothing.
`app/flyToCells.js` is the helper the fiesta calendar, the timeline, What's new, the expeditions and a lens's
`fly_to` list use: `flyToMark(app, {cells, states}, scale, fitOptions)` highlights hexes or provinces and fits them in
the view, and `flyToCells(app, cells, scale)` does it for hexes; `FLY_SCALE`, `FEW` and `FEW_SCALE` are the zoom of
those flights.
The calendar and the climate share one month (`ext/month.js`, hash key
`mes`): a link with `mes` opens the page whose lens it carries, and `mes` alone opens the calendar. Moving between the
two keeps the month; closing the last one open puts it back to this month, so a page opened again shows what the URL,
which has lost `mes`, would open. The API:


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
  over_banners: true,          // optional (may be a getter, e.g. by zoom); its hit wins over a city banner too: draw
                               // those marks over the banners (an overlay at z 100+)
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

**Overlays** (`app.registerOverlay({id, z, space: "world"|"screen", draw(ctx, cam, app), snapshot?}) → remove()`) draw
every frame over the cached map, by z: below 0 they cover the map itself and the selection, the hover outline and
`setHighlight` marks go over them (the fog of war, z −10); from 0 to 99 they go over those marks and under the city
banners (the game's guesses, z 40); from 100 they go over the banners (the advisors' beacon, z 120). Share images follow
the same order: `snapshot` overlays under 100 go under the image's banners and those from 100 over them.
`app.bannerRects(cam = app.cam)` → `[{x, y, w, h, city}]` (screen css px of that camera): the banners last drawn through
`cam`, the live map's or a share image's, so an overlay from z 100 can keep clear of them (ext/mudarte).

**Hover and click.** The hover tooltip and the click ask the same question (`pointerTarget`, `app/api.js`): a city banner
wins, unless a layer with `over_banners` has an item there; otherwise the layers are asked (highest z first, only those
drawn at the current zoom): the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip
otherwise). A layer whose `click` is `tapShows(tip)` (`ui/tooltip.js`) shows that tooltip on a touch or pen tap and
takes the click; a mouse click goes on. The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them. Before any of that,
the `"tap"` event gets the same `ev` for every click: it is for watching (the fog of war explores the hex), so its
handlers must not return true.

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

**Lenses built in the browser.** `app.setLens(lens object)` colours the map with a lens that is not in lenses.json
(the advisors' do). `app.addLens(lens, {after: id})` also puts one in the lens picker, after that lens of lenses.json, so
`#lens=<its id>` opens it once added (throws on a taken id). Such a lens may carry `shareNote() → string | null`: a line
the share image prints in the map's bottom-left corner (what its marks on the map mean; ext/mudarte). After replacing the active lens's `values` (a new array),
`names`, `labels` or texts, `app.refreshLens()` paints it again, legend and minimap included, keeping the band.
`app.lensDock.setCompare(partial)` lays comparisons over the legend (the `compare` extension uses it; nothing
shows until it is called): `weights` (per cell, or null: the histogram counts what each hex weighs instead of one per
hex), `marks` (`[{id: "here", cell} | {id: "nation", v, label}]`: a tick at that hex's value, read from the lens when
the legend draws, or at a value; on a categorical legend a `here` mark outlines the hex's swatch, `.lg-cat.here`),
`subset` (`{cells}`: those hexes' bars drawn as an outline, scaled to their own maximum) and `slot(el, lens)` (called
after each legend render with a `.lg-cmp` box under the scale; that box and the marks' layer `.lg-marks` exist only while
a slot is set, so a page without the extension has the legend it always had). Keys merge; a new lens clears `marks` and `subset` and keeps `weights`. `lensBins(lens, owner, {weights,
cells})` (ui/lenses.js) is the histogram itself: `{counts, n, max}` over 40 bins.
Such a lens can hold minutes: `format: "clock"` shows them as a time of day ("22:01") and `format: "duration"` as hours
and minutes ("15 h 24 min"), in the tooltip, the legend's ticks and the Almanac; `note` is a line under the legend's
title. Optional for such a lens: `heading`, the name of what it shows now, for the legend's title and the tooltip
(`name` stays in the picker); `tip(cell)`, a line of plain text (or a list of lines) the tooltip asks for the hex under
the pointer, instead of `names`/`labels` built for every hex; `scale_text`, the Almanac's line about its scale when its domain changes with
the user's choices; `decimals`, for `format: "float"`, writes every value with that many decimals ("23,0 °C" next to
"23,1 °C"; without it a value of 10 or more drops them); `click_hint`, the tooltip's last line in place of "Click to open
<province>" when the lens's panel takes the click, and with `click_city: true` also in place of "Click to open the city"
on a city (the route panel takes city clicks); `keeps_city_clicks: true`, City View leaves a click on a city to the
lens's own `mapclick` handler even with no mode open («¿Tren o coche?»); `signed: true`, for `format: "int"` or `"float"`, writes a balance
with its sign ("+5,4", "−5,4" with U+2212) in the tooltip and the legend's ticks; `domain: null` while its values are not in yet (the legend shows its
name and description only, and the map paints its land as no data). Its `source` is an id of sources.json, and the
legend never gives it the lenses.json `vintage`.
A lens that opens a panel in the left dock with it (the calendar, the sun lens, the reservoirs, the climate, the
timeline) uses `lensPanel(app, lens, {mode, open, close})` from `app/lensPanel.js`: the lens and the mode open and close
together, and `#lens=<id>` opens both. Several lenses can share one panel (`lensPanel(app, [lenses], {…, pick})`, the
climate's four, the timeline's two): moving between them keeps it open, and `pick()` names the lens it opens on (the first by default).
`keeps` lists lenses of `lenses.json` the panel shows that must not open it (a game request or an advisor puts them on in
its own mode): picking one keeps an open panel open («Cazador y presa»'s lynx and wolf). On a
phone the dock is a bottom sheet that covers the legend: `panelKey()` in the panel's HTML and `updatePanelKey(dock, lens,
label)` give it the lens's ramp and three ticks, shown on phones only (the sun lens and the climate).

**Lenses.** Legend ticks print numbers only (plus short units: %, $, min, /km²); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("adherents per 100 residents"), not part of the number. `lens.note` is shown in the legend; `format: "category"` lenses get a swatch legend (see lenses.json).

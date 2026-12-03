"""«Cazador y presa»: what was hunted in each province and where the prey lived, beside the lynx and wolf lenses
(DECISIONS A166, E445-E448). Three lenses for the picker (group "Fauna", after spain_fauna's five) and one file the
panel loads when it opens (web/js/ext/cazador, docs/DATA_CONTRACTS.md `cazador_presa.json`).

* **Harvest lenses** (`caza_conejo`, `caza_corzo`, `caza_jabali`): the animals of the species hunted in the province
  (miteco_caza, Anuario de Estadística Forestal 2024) per 100 km² of the province, its SIANE polygons measured with
  spain_parecidos.area_km2. One value per province (`values_by: "state"`). A province the sheet leaves blank, or has no
  row for, is null with `null_label`, never 0 and never filled from another year. Spain's figure (`national`, basis
  `provinces_area`) is the sum of the provinces with a figure over their area, and the description names the
  provinces left out. Each note names the species' atlas lens in the panel (A127).
* **Atlas presence** (`atlas`, in the file, for the panel's own lenses): the share of each land hex inside the 10 km
  UTM squares where the Atlas de los Mamíferos Terrestres (2007; bdn_ieet) records the species, as a whole percent.
  Each 1 km lattice point (spain_lattice) is written in the UTM zone its longitude falls in (`utm_code`), the zone the
  atlas names its squares in; spain_fauna.cell_codes and shares do the counting, as for the EEA squares.
* **Pairs**: the lynx and the rabbit, the wolf and the roe deer and wild boar (red deer only in the table), each with
  its line and the strategy's quote and page (miteco_caza.CITATIONS). `point_to_panel` adds a line to the lynx and wolf
  lenses' notes (spain_fauna) that names the panel and the lens that opens it.

The builder is spain.py, which calls `lenses()` after spain_fauna's; SOURCES go into its REQUIRES. spain_unciv_caza
reads `province_km2` and `harvest_density` for the Unciv Deer. `check()` is found by pipeline/check.py.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, and_list, tr
from ..core.store import load_interim
from ..core.utm import lonlat_to_utm
from ..countries import active
from ..sources.es.provinces import PROVINCES, display_name
from .spain_fauna import GROUP, cell_codes, shares
from .spain_lens_units import units
from .spain_national import national
from .spain_parecidos import area_km2

SOURCES = ["miteco_caza", "bdn_ieet"]
FILE = "cazador_presa"
VERSION = 1
PER_KM2 = 100  # the lenses count per 100 km²
HUNTED = ("conejo", "corzo", "jabali")  # a lens each, in this order
TABLE = ("conejo", "corzo", "jabali", "ciervo", "gamo")  # the fold's columns
MIN_PROVINCES = 40  # check(): provinces with a figure each lens needs (2024: rabbit 44, roe deer 42, wild boar 44)
MIN_ATLAS_HEXES = 300  # check(): land hexes > 0 each atlas lens needs
FILE_GZIP_BUDGET = 30_000  # check(): cazador_presa.json gzipped, the panel's first download (16 kB on 3 Dec 2026)

# The titles of the panel's atlas lenses (web/js/i18n cazador.atlas.*), which the harvest lenses' notes name (A127).
SPECIES = {
    "conejo": {"name": tr("Conejos cazados", "Rabbits hunted"), "emoji": "🐇", "icon": "l-rabbit",
               "atlas": tr("Conejo: dónde vivía (atlas 2007)", "Rabbit: where it lived (2007 atlas)"),
               "word": tr("el conejo", "the rabbit"), "plural": tr("conejos", "rabbits"),
               "ramp": ["#191410", "#3d3226", "#64513b", "#8d7152", "#b8936a", "#e5b784"]},
    "corzo": {"name": tr("Corzos cazados", "Roe deer hunted"), "emoji": "🦌", "icon": "l-roe-deer",
              "atlas": tr("Corzo: dónde vivía (atlas 2007)", "Roe deer: where it lived (2007 atlas)"),
              "word": tr("el corzo", "the roe deer"), "plural": tr("corzos", "roe deer"),
              "ramp": ["#14140c", "#33351f", "#545833", "#777c47", "#9ca25c", "#c2c972"]},
    "jabali": {"name": tr("Jabalíes cazados", "Wild boar hunted"), "emoji": "🐗", "icon": "l-boar",
               "atlas": tr("Jabalí: dónde vivía (atlas 2007)", "Wild boar: where it lived (2007 atlas)"),
               "word": tr("el jabalí", "the wild boar"), "plural": tr("jabalíes", "wild boar"),
               "ramp": ["#160f10", "#38262a", "#5c3e44", "#82575f", "#a9727b", "#d18e99"]},
}
# Where each species has spread since the atlas, in the wolf strategy's words (2022, pp. 22-23); none for the rabbit.
SINCE = {
    "corzo": tr(" La estrategia del lobo de 2022 dice que el corzo ha ampliado su área desde entonces.",
                " The 2022 wolf strategy says the roe deer has widened its range since then."),
    "jabali": tr(" La estrategia del lobo de 2022 ve crecer la población de jabalí por los ejemplares cazados.",
                 " The 2022 wolf strategy reads a growing wild boar population in the numbers hunted."),
}
UNIT = tr("cazados por cada 100 km²", "hunted per 100 km²")
NULL_LABEL = tr("Sin cifra en el anuario de 2024", "No figure in the 2024 yearbook")
NOTE = tr("Animales abatidos en la provincia, según el Anuario de Estadística Forestal 2024: lo que se cazó, no un "
          "censo de la especie. Una provincia sin cifra sale sin dato, nunca como cero. Dónde vivía la especie lo "
          "muestra «{atlas}», en el panel «Cazador y presa» que abre esta lente.",
          "Animals shot in the province, from the Anuario de Estadística Forestal 2024: what was hunted, not a census "
          "of the species. A province with no figure shows no data, never zero. Where the species lived is in "
          "“{atlas}”, in the “Hunter and prey” panel this lens opens.")
# The line point_to_panel adds to the lynx and wolf lenses' notes: the panel, and the harvest lens (and its group in
# the picker) that opens it. Notes are plain text (ui/lenses.js noteHtml), so the lens is named, not linked.
POINTERS = {
    "lynx": tr(" Su presa, el conejo, sale junto a él en el panel «Cazador y presa», que abre la lente «Conejos cazados» "
               "del grupo Fauna.",
               " Its prey, the rabbit, is beside it in the “Hunter and prey” panel, which the “Rabbits hunted” lens "
               "in the Wildlife group opens."),
    "wolf": tr(" Sus presas, el corzo y el jabalí, salen junto a él en el panel «Cazador y presa», que abre la lente "
               "«Corzos cazados» del grupo Fauna.",
               " Its prey, the roe deer and the wild boar, are beside it in the “Hunter and prey” panel, which the "
               "“Roe deer hunted” lens in the Wildlife group opens."),
}
LINES = {
    "lynx": tr("El conejo es al menos el 70 % de lo que come el lince, en peso.",
               "Rabbit is at least 70% of what the lynx eats, by weight."),
    "wolf": tr("Para saber cuánto tiene el lobo para comer, el ministerio mira cuántos jabalíes, ciervos y corzos se "
               "cazan.",
               "To gauge how much the wolf has to eat, the ministry looks at how many wild boar, red deer and roe deer "
               "are hunted."),
}


def province_km2(provinces: list[dict]) -> dict[str, float]:
    """INE code → the province's area in km² (SIANE polygons, spain_parecidos.area_km2), to one decimal: the area the
    lenses divide by and the panel's table shows."""
    return {p["fips"]: round(area_km2(p["rings"]), 1) for p in provinces}


def density(count: int | None, km2: float) -> float | None:
    """`count` per PER_KM2 km², two decimals under 10 and whole from 10, as the lens writes it (decimals, whole_from); None
    without a count."""
    if count is None:
        return None
    v = count / km2 * PER_KM2
    return round(v, 2) if v < 10 else round(v)


def harvest_density(hunted: dict[str, dict], km2: dict[str, float], species: tuple[str, ...]
                    ) -> tuple[dict[str, float], float]:
    """(INE code → animals of `species` hunted per km², Spain's per km²) over the provinces with a figure for at least
    one of them; a blank species counts as none in a province that has the others."""
    with_figure = {c: p for c, p in hunted.items() if any(p[s] is not None for s in species)}
    counts = {c: sum(p[s] or 0 for s in species) for c, p in with_figure.items()}
    spain = sum(counts.values()) / sum(km2[c] for c in counts)
    return {c: n / km2[c] for c, n in counts.items()}, spain


def utm_code(lon: float, lat: float) -> tuple[int, int, int]:
    """(zone, x0, y0) of the 10 km UTM square a point falls in, in the zone its longitude is in (the atlas's own)."""
    zone = int((lon + 180) // 6) + 1
    x, y = lonlat_to_utm(lon, lat, zone)
    return zone, int(x // 10000) * 10000, int(y // 10000) * 10000


def province_names(codes: list[str]) -> list[str]:
    return [display_name(PROVINCES[c][1]) for c in codes]


def harvest_lens(sp: str, values: dict[str, float | None], header: str, missing: list[str], spain: float,
                 with_figure: int, label: str) -> dict:
    meta = SPECIES[sp]
    left_out = tr(" Sin cifra: {names}.", " No figure: {names}.").format(names=and_list(missing)) if missing else ""
    description = tr(
        "Los {plural} cazados en la provincia, según el {label}, por cada 100 km² de la provincia (su superficie en el "
        "SIANE del IGN). En España, {spain} por cada 100 km² en las {n} provincias con cifra.{left_out} El anuario cuenta los animales "
        "abatidos en la caza; una provincia donde se caza poco no es por eso una provincia con pocos. La hoja de "
        "capturas se titula «{header}».",
        "The {plural} hunted in the province, from the {label}, per 100 km² of the province (its area in IGN's SIANE). "
        "Spain: {spain} per 100 km² over the {n} provinces with a figure.{left_out} The yearbook counts the animals shot by "
        "hunters; a province where little is hunted is not for that reason a province with few. The captures sheet "
        "is headed “{header}”.").format(
        plural=meta["plural"], label=label, spain=Num(spain, 2 if spain < 10 else 0), n=with_figure,
        left_out=left_out, header=header)
    return {
        "id": f"caza_{sp}", "group": GROUP, "name": meta["name"], "icon": meta["icon"], "emoji": meta["emoji"],
        "ramp": meta["ramp"], "unit": UNIT, "format": "float", "decimals": 2, "whole_from": 10, "scale": "log",
        "higher_is": "neutral", "source": "miteco_caza", "also_sources": ["siane"], "note": NOTE.format(atlas=meta["atlas"]),
        "null_label": NULL_LABEL, "description": description, "values_by": "state", "touch_details": True,
        **national(spain, "provinces_area", 2 if spain < 10 else 0),
        "units": units("province", values, 2),
    }


def atlas_entry(sp: str, values: list, cells: int, points: int) -> dict:
    """The panel's presence lens of `sp`: whole percents per hex, its description and note. Its name is the panel's
    (web/js/i18n), and its unit and scale those of the lynx lens."""
    meta = SPECIES[sp]
    return {
        "values": values,
        "description": tr(
            "Cada hexágono muestra qué parte de su superficie cae en las {n} cuadrículas UTM de 10 km donde el Atlas "
            "de los Mamíferos Terrestres de España registró {word}, según la base de datos del Inventario Español de "
            "Especies Terrestres (MITECO, edición de 2015). La parte se mide en {points} puntos por hexágono, a 1 km "
            "unos de otros, y cada punto busca su cuadrícula en su propio huso UTM, como las nombra el atlas.",
            "Each hex shows how much of it lies inside the {n} UTM squares of 10 km where the Atlas de los Mamíferos "
            "Terrestres de España recorded {word}, from the database of the Inventario Español de Especies Terrestres "
            "(MITECO, 2015 edition). The part is measured at {points} points per hex, 1 km apart, and each point finds "
            "its square in its own UTM zone, as the atlas names them.").format(word=meta["word"], n=cells,
                                                                                points=points),
        "note": tr("Cuadrículas del atlas de 2007.", "Squares of the 2007 atlas.") + SINCE.get(sp, "") + tr(
            " Una cuadrícula vacía no prueba que la especie no esté. El lince y el lobo usan otra red y otro periodo "
            "(EEA, 2013-2018).",
            " An empty square does not prove the species is absent. The lynx and the wolf use another grid and period "
            "(EEA, 2013-2018).") + tr(" Lo que se cazó en cada provincia lo muestra «{name}».",
                                      " What was hunted in each province is in “{name}”.").format(name=meta["name"]),
    }


def province_row(p: dict | None, km2: float) -> dict | None:
    """A province of the fold's table: its km² and the counts of TABLE (None where blank)."""
    if p is None:
        return None
    return {"km2": km2, **{s: p["hunted"][s] for s in TABLE}}


def pair(key: str, cite: dict, prey: list[str]) -> dict:
    return {"predator": key, "prey": prey, "line": LINES[key],
            "quote": cite["quote"], "cite": {"url": cite["url"], "page": cite["page"], "title": cite["title"]}}


def point_to_panel(lenses: list[dict]) -> None:
    """Add POINTERS to the notes of the lynx and wolf lenses of `lenses` (spain_fauna's), in place."""
    for lens in lenses:
        if lens["id"] in POINTERS:
            lens["note"] = lens["note"] + POINTERS[lens["id"]]


def lenses(world: dict, proj, grid: HexGrid, municipalities: list[dict], points=None,
           caza: dict | None = None, ieet: dict | None = None, siane_provinces: list[dict] | None = None
           ) -> tuple[list[dict], dict[str, dict]]:
    """The three harvest lenses, and {FILE: the panel's file}. `points` are spain_lattice.land_points (computed by
    cell_codes when not given); the interims load when not given."""
    caza = load_interim("miteco_caza") if caza is None else caza
    ieet = load_interim("bdn_ieet") if ieet is None else ieet
    km2 = province_km2(load_interim("siane")["provinces"] if siane_provinces is None else siane_provinces)
    owner = world["owner"]
    codes = [s["fips"] if isinstance(s, dict) else s for s in world["states"]]
    hunted = caza["provinces"]
    out = []
    for sp in HUNTED:
        by_code = {c: density(hunted[c]["hunted"][sp], km2[c]) if c in hunted else None for c in codes}
        shown = [c for c in codes if by_code[c] is not None]
        if not shown:
            raise RuntimeError(f"miteco_caza: no province has a figure for {sp} in the sheet «{caza['header']}»")
        missing = province_names([c for c in codes if by_code[c] is None])
        spain = sum(hunted[c]["hunted"][sp] for c in shown) / sum(km2[c] for c in shown) * PER_KM2
        lens = harvest_lens(sp, {c: by_code[c] for c in shown}, caza["header"], missing, spain, len(shown),
                            caza["label"])
        lens["values"] = [by_code[codes[o]] if o >= 0 else None for o in owner]
        print(f"    caza_{sp}: {len(shown)} provinces, Spain {spain:.2f} per 100 km²; no figure: {', '.join(missing)}")
        out.append(lens)

    counts, per_hex = cell_codes(owner, proj, grid, municipalities, points=points, code_of=utm_code)
    squares = {code: tuple(c) for code, c in ieet["squares"].items()}
    atlas = {}
    for sp in HUNTED:
        cells = {squares[c] for c in ieet["species"][sp]["cells"]}
        values = [None if v is None else round(v * 100) for v in shares(counts, per_hex, cells, len(owner))]
        print(f"    atlas {sp}: {len(cells)} squares, {sum(1 for v in values if v)} land hexes > 0")
        atlas[sp] = atlas_entry(sp, values, len(cells), per_hex)

    cites = caza["citations"]
    doc = {
        "version": VERSION, "atlas": atlas,
        "harvest": {
            "label": caza["label"], "header": caza["header"],
            "spain": caza["spain"], "method": {k: cites["method"][k] for k in ("quote", "url", "page")},
            "provinces": [province_row(hunted.get(c), km2[c]) for c in codes],
        },
        "pairs": [pair("lynx", cites["lynx"], ["conejo"]), pair("wolf", cites["wolf"], ["corzo", "jabali"])],
    }
    return out, {FILE: doc}


def problems(lenses_by_id: dict, doc: dict | None, n_hexes: int, gz: int) -> list[str]:
    """What is wrong with the harvest lenses of lenses.json and the panel's file (`gz`: its gzipped size)."""
    bad = []
    for sp in HUNTED:
        lens = lenses_by_id.get(f"caza_{sp}")
        if lens is None:
            bad.append(f"lens caza_{sp} missing")
            continue
        vals = [v for v in lens["values"] if v is not None]
        if lens.get("group") != GROUP or lens.get("values_by") != "state":
            bad.append(f"caza_{sp}: group {lens.get('group')!r}, values_by {lens.get('values_by')!r}")
        if any(not isinstance(v, (int, float)) or v < 0 for v in vals):
            bad.append(f"caza_{sp}: a negative or non-number value")
        if len(vals) < MIN_PROVINCES:
            bad.append(f"caza_{sp}: {len(vals)} provinces with a figure, fewer than {MIN_PROVINCES}")
    if doc is None:
        return bad + [f"{FILE}.json missing"]
    for sp in HUNTED:
        values = (doc.get("atlas", {}).get(sp) or {}).get("values")
        if not isinstance(values, list) or len(values) != n_hexes:
            bad.append(f"{FILE}.json: atlas {sp} needs one value per hex ({n_hexes})")
        elif any(v is not None and not (isinstance(v, int) and 0 <= v <= 100) for v in values):
            bad.append(f"{FILE}.json: atlas {sp} has a value outside 0..100")
        elif sum(1 for v in values if v) < MIN_ATLAS_HEXES:
            bad.append(f"{FILE}.json: atlas {sp} has fewer than {MIN_ATLAS_HEXES} hexes > 0")
    if gz > FILE_GZIP_BUDGET:
        bad.append(f"{FILE}.json: {gz / 1e3:.0f} kB gzipped, budget {FILE_GZIP_BUDGET / 1e3:.0f} kB")
    return bad


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has the three harvest lenses in Fauna, one figure per province, at least MIN_PROVINCES of them; the
    panel's file has the three atlas lenses, one whole percent per hex, within FILE_GZIP_BUDGET. lenses.json's own
    budget is lens_files.check. Nothing to check on another country's map."""
    if active().id != "es":
        return []
    web_dir = Path(web_dir)
    lenses_by_id = {l["id"]: l for l in json.loads((web_dir / "lenses.json").read_text())["lenses"]}
    n = len(json.loads((web_dir / "world.json").read_text())["owner"])
    path = web_dir / f"{FILE}.json"
    doc = json.loads(path.read_text()) if path.exists() else None
    gz = len(gzip.compress(path.read_bytes(), 9)) if doc else 0
    bad = problems(lenses_by_id, doc, n, gz)
    if bad:
        return [("FAIL", f"cazador y presa: {m}") for m in bad]
    counts = {sp: sum(v is not None for v in lenses_by_id[f"caza_{sp}"]["values"]) for sp in HUNTED}
    return [("PASS", "cazador y presa: provinces with a figure " + ", ".join(f"{k} {v}" for k, v in counts.items())
             + f"; {FILE}.json {gz / 1e3:.0f} kB gzipped, budget {FILE_GZIP_BUDGET / 1e3:.0f} kB")]

"""Spain's livestock lenses (group "Territorio"): how much stock each agricultural comarca keeps and which species
weighs most there, from the INE's Censo Agrario 2020 (pipeline/sources/es/censo_agrario.py).

* **Geography**: the agricultural comarca, the finest one the census publishes complete. A hex takes the comarca of
  its municipality (`world["county"]`, the rule spain_unciv's horses use). The municipal tables hide a quarter of the
  municipalities and swap data between nearby ones, so they are not used.
* **Livestock** (`livestock`): the comarca's livestock units (UGT) ÷ its area (comarca_km2: its municipalities'
  SIANE polygons in the map's equal-area km), the same value on all its hexes. The hexes only say which comarca a
  place is in: a municipality goes to the hexes most of whose samples it holds, so a small comarca has fewer hexes than
  its area. `national` is Spain's: all the UGT shown ÷ the area of those comarcas.
* **Main livestock** (`livestock_main`): the species with the most UGT in the comarca, ties broken by the order of
  SPECIES.
* A comarca with no UGT and Ceuta and Melilla, whose cells INE hides, are null on both, with their reason as
  `null_label`. INE's table 51175 gives beehives and equines no UGT (it publishes them as 0), so they are left out.

The builder is spain.py, which calls `lenses()`; SOURCES go into its REQUIRES. `check()` is found by pipeline/check.py.
Rules: DECISIONS.md E230, F94.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import ring_area
from ..core.lang import Num, Text, join_texts, pct, tr
from ..core.store import load_interim
from ..countries import active
from ..sources.es.provinces import PROVINCES, display_name
from .lenses import places_file
from .spain_lens_units import comarca_units
from .spain_national import national as national_figure

SOURCES = ["ine_censo_agrario", "siane"]
GROUP = "land"
IDS = ("livestock", "livestock_main")
# Their tooltip lines, one per comarca ({names, labels}, places_from), loaded when the lens first opens.
FILES = ("ganaderia_comarcas", "ganado_principal_comarcas")
# The species with UGT, in the tie-break order: id of the interim file → (name, word in a sentence, colour).
SPECIES = {
    "bovino": (tr("Bovino", "Cattle"), tr("bovino", "cattle"), "#b0743c"),
    "ovino": (tr("Ovino", "Sheep"), tr("ovino", "sheep"), "#e6dcb8"),
    "caprino": (tr("Caprino", "Goats"), tr("caprino", "goats"), "#8a9a4a"),
    "porcino": (tr("Porcino", "Pigs"), tr("porcino", "pigs"), "#e8899c"),
    "aves": (tr("Aves", "Poultry"), tr("aves", "poultry"), "#e3c13b"),
    "conejas": (tr("Conejas madres", "Breeding rabbits"), tr("conejas madres", "breeding rabbits"), "#8e9ed4"),
}
UNIT = tr("unidades ganaderas (UGT) por km²", "livestock units (LU) per km²")
SHORT_UNIT = tr("UGT/km²", "LU/km²")
TOLERANCE = 0.001  # check(): Σ density × area may differ from Spain's UGT by this share (the 1-decimal rounding)
NOTE = tr(
    "Censo Agrario 2020: el ganado del 30 de septiembre de 2020 por comarca agraria, porque el INE oculta un cuarto de "
    "los municipios. Cada explotación cuenta en su parcela más grande, así que una comarca puede llevar el ganado de "
    "explotaciones que pastan o crían fuera de ella. Las unidades ganaderas (UGT) pesan cada animal con los "
    "coeficientes del Reglamento (UE) 2018/1091 que aplica el INE (vaca lechera 1, oveja 0,1, pollo 0,007): miden "
    "cuánto ganado hay, no su bienestar ni lo que contamina. La tabla del INE no da UGT a los équidos ni a las "
    "colmenas, que quedan fuera.",
    "Censo Agrario 2020: livestock on 30 September 2020 by agricultural comarca, because INE hides a quarter of the "
    "municipalities. Each holding counts at its largest parcel, so a comarca can carry the stock of holdings that graze "
    "or breed outside it. Livestock units weigh each animal by the coefficients of Regulation (EU) 2018/1091 that INE "
    "applies (dairy cow 1, sheep 0.1, broiler 0.007): they measure how much stock there is, not its welfare or what it "
    "pollutes. INE's table gives equines and beehives no livestock units, so they are left out.")


def comarca_cells(geoids: list[str], county: list[int], comarca_of: dict[str, str]) -> dict[str, list[int]]:
    """Comarca → its hexes: those whose municipality (`county`, an index into `geoids`) is in it. A municipality with
    no comarca (Usansolo, split off in 2022) gives none."""
    cells: dict[str, list[int]] = defaultdict(list)
    for c, k in enumerate(county):
        if k >= 0 and (comarca := comarca_of.get(geoids[k])):
            cells[comarca].append(c)
    return cells


def ugt(stock: dict) -> dict[str, int]:
    """The UGT of each species of SPECIES in a comarca's `livestock`."""
    return {sp: stock[sp]["ugt"] for sp in SPECIES}


def main_species(by_species: dict[str, int]) -> int | None:
    """Index in SPECIES of the species with the most UGT, the first in SPECIES on a tie; None with no UGT."""
    best = max(SPECIES, key=lambda sp: (by_species[sp], -list(SPECIES).index(sp)))
    return list(SPECIES).index(best) if by_species[best] > 0 else None


def comarca_km2(municipalities: list[dict], proj, comarca_of: dict[str, str]) -> dict[str, float]:
    """Comarca → its area in km²: the SIANE polygons of its municipalities (`rings` in lon/lat, holes the other way
    round) projected to the map's equal-area km."""
    areas: dict[str, float] = defaultdict(float)
    for m in municipalities:
        if comarca := comarca_of.get(m["geoid"]):
            areas[comarca] += abs(sum(ring_area([proj(*p) for p in ring]) for ring in m["rings"]))
    return dict(areas)


def place(code: str, name: str) -> Text:
    """'Comarca agraria de Terra Chá (Lugo)' / 'Terra Chá agricultural comarca (Lugo)': the comarca and its province
    (comarca codes start with the province's), the province left out where it has the comarca's name (Ceuta)."""
    province = display_name(PROVINCES[code[:2]][1])
    where = "" if province == name else f" ({province})"
    of = "del " + name[3:] if name.startswith("El ") else "de " + name
    return tr("Comarca agraria {of}{where}", "{name} agricultural comarca{where}").format(of=of, name=name, where=where)


def share_text(by_species: dict[str, int], k: int) -> Text:
    """'bovino 81 %' / 'cattle 81%': the main species and its share of the comarca's UGT."""
    sp = list(SPECIES)[k]
    share = by_species[sp] / sum(by_species.values())
    return SPECIES[sp][1].map(lambda s, lang: f"{s} {pct(share, 0, lang)}")


def lenses(world: dict, proj, municipalities: list[dict]) -> tuple[list[dict], dict[str, dict]]:
    """The two livestock lenses on the interim world (`counties` are municipality codes), with the map's projection
    and SIANE's municipalities for the comarcas' areas; and their places_from files by name (FILES)."""
    census = load_interim("ine_censo_agrario")
    cells = comarca_cells(world["counties"], world["county"], census["comarca_of"])
    areas = comarca_km2(municipalities, proj, census["comarca_of"])
    size = len(world["owner"])
    density: list[float | None] = [None] * size
    main: list[int | None] = [None] * size
    labels: list[list[int] | None] = [None] * size
    names, main_names = [], []
    hidden, empty = [], []
    total_ugt = shown_area = 0
    by_comarca: dict[str, float | None] = {}
    for code, comarca in sorted(census["comarcas"].items()):
        hexes = cells.get(code)
        if not hexes:
            continue
        where = place(code, comarca["name"])
        k = len(names)
        by_species = ugt(comarca["livestock"]) if comarca["livestock"] else None
        category = main_species(by_species) if by_species else None
        if by_species:  # Spain's area: every comarca with figures, with UGT or none
            shown_area += areas[code]
        if category is None:  # hidden, or no UGT: null on both lenses, null_label says why
            (empty if by_species else hidden).append(comarca["name"])
            names.append(where)
            main_names.append(where)
            value = None
        else:
            total = sum(by_species.values())
            total_ugt += total
            value = round(total / areas[code], 1)
            share = share_text(by_species, category)
            names.append(where + ": " + share)
            main_names.append(tr("{where}: {share} de las UGT", "{where}: {share} of the LU").format(
                where=where, share=share))
        for c in hexes:
            density[c], main[c], labels[c] = value, category, [k]
        by_comarca[code] = value
    national = round(total_ugt / shown_area, 1)
    reasons = ([tr("Sin ganado censado ({names})", "No livestock in the census ({names})").format(
        names=", ".join(empty))] if empty else []) + (
        [tr("Cifras ocultas por el INE ({names})", "Figures withheld by INE ({names})").format(names=", ".join(hidden))]
        if hidden else [])
    null_label = join_texts(reasons, "; ") if reasons else None
    categories = [{"id": sp, "name": name, "color": color} for sp, (name, _, color) in SPECIES.items()]
    common = {"group": GROUP, "source": "ine_censo_agrario", "note": NOTE, "touch_details": True,
              **({"null_label": null_label} if null_label else {})}
    how = tr(
        "Cada hexágono toma la comarca agraria del INE de su municipio. ",
        "Each hex takes the INE agricultural comarca of its municipality. ")
    counts = Counter(v for v in main if v is not None)
    print(f"    livestock: {len(names)} comarcas on the map, Spain {national} UGT/km²; hidden {hidden}; no UGT {empty}; "
          "main species hexes " + ", ".join(f"{sp} {counts[k]}" for k, sp in enumerate(SPECIES)))
    return [
        {"id": "livestock", "name": tr("Ganadería", "Livestock"), "icon": "l-livestock", "emoji": "🐄",
         "unit": UNIT, "format": "float", "decimals": 1, "scale": "log", "higher_is": "neutral",
         "ramp": ["#3d2f1b", "#5c4526", "#7f5f33", "#a77d40", "#d3a64f", "#ffd56a"],
         **national_figure(national, "source", 1),
         "description": how + tr(
             "Su valor son las unidades ganaderas (UGT) de la comarca divididas por la superficie de la comarca (la de "
             "sus municipios en el SIANE del IGN); en España, {spain}. Las UGT suman bovino, ovino, caprino, porcino, "
             "aves y conejas madres con los coeficientes del Reglamento (UE) 2018/1091. El tooltip da la comarca y la "
             "especie con más UGT.",
             "Its value is the comarca's livestock units (LU) divided by the comarca's area (that of its municipalities "
             "in IGN's SIANE); Spain: {spain}. The LU add up cattle, sheep, goats, pigs, poultry and breeding rabbits "
             "with the coefficients of Regulation (EU) 2018/1091. The tooltip gives the comarca and the species with "
             "the most LU.").format(spain=Num(national, 1)),
         "values": density, "places_from": FILES[0], **common,
         "units": comarca_units(by_comarca, {c: census["comarcas"][c]["name"] for c in by_comarca}, cells, 1)},
        {"id": "livestock_main", "name": tr("Ganado principal", "Main livestock"), "icon": "l-livestock-main",
         "emoji": "🐖", "unit": tr("especie con más UGT en la comarca", "species with the most LU in the comarca"),
         "format": "category", "scale": "linear", "higher_is": "neutral", "categories": categories,
         "ramp": [c["color"] for c in categories], "domain": [0, len(categories) - 1], "hide_empty": True,
         "description": how + tr(
             "Su color es la especie con más unidades ganaderas (UGT) en la comarca; un empate va a la primera de la "
             "leyenda. En muchas comarcas ninguna llega a la mitad, así que el tooltip da qué parte de las UGT es suya.",
             "Its colour is the species with the most livestock units (LU) in the comarca; a tie goes to the first in "
             "the legend. In many comarcas none reaches half, so the tooltip gives its share of the LU."),
         "values": main, "places_from": FILES[1], **common},
    ], {FILES[0]: places_file(names, labels), FILES[1]: places_file(main_names, labels)}


def problems(lenses_by_id: dict, world: dict, census: dict, areas: dict[str, float]) -> tuple[list[str], list[str]]:
    """(what is wrong, what to note) with the two lenses of lenses.json, on the interim world and census and the
    comarcas' areas (comarca_km2)."""
    bad = []
    for lens_id in IDS:
        lens = lenses_by_id.get(lens_id)
        if lens is None:
            bad.append(f"lens {lens_id} missing")
        elif lens.get("group") != GROUP or not lens.get("note"):
            bad.append(f"lens {lens_id}: group {lens.get('group')!r}, note {'present' if lens.get('note') else 'missing'}")
    if bad:
        return bad, []
    density, main = lenses_by_id["livestock"]["values"], lenses_by_id["livestock_main"]["values"]
    n_cats = len(lenses_by_id["livestock_main"]["categories"])
    if any(v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0) for v in density):
        bad.append("livestock: a negative or non-number value")
    if any(v is not None and (not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < n_cats) for v in main):
        bad.append("livestock_main: a category index out of range")
    if bad:  # the sums below need numbers and indices
        return bad, []
    cells =comarca_cells(world["counties"], world["county"], census["comarca_of"])
    wrong = [c for code, hexes in cells.items() for c in hexes
             if main[c] != (main_species(ugt(census["comarcas"][code]["livestock"]))
                            if census["comarcas"][code]["livestock"] else None)]
    if wrong:
        bad.append(f"livestock_main: {len(wrong)} hexes disagree with their comarca's main species (hex {wrong[0]})")
    spain = sum(sum(ugt(c["livestock"]).values()) for c in census["comarcas"].values() if c["livestock"])
    uneven = [code for code, hexes in cells.items() if len({density[c] for c in hexes}) > 1]
    if uneven:
        bad.append(f"livestock: {len(uneven)} comarcas with more than one density (comarca {uneven[0]})")
    mapped = sum((density[hexes[0]] or 0) * areas.get(code, 0) for code, hexes in cells.items())
    if abs(mapped - spain) > TOLERANCE * spain:
        bad.append(f"livestock: Σ comarca density × comarca area is {mapped:.0f} UGT, Spain's census {spain}")
    counts = Counter(v for v in main if v is not None)
    cats = lenses_by_id["livestock_main"]["categories"]
    return bad, [f"{len(cells)} comarcas on the map; main livestock hexes: "
                 + ", ".join(f"{cats[k]['id']} {counts[k]}" for k in range(n_cats))]


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has both livestock lenses in Land with a note, one non-negative density per comarca that, times
    the comarca's area, adds back up to the census's UGT, and each hex's main species that of its comarca. Nothing to check on another country's map."""
    if active().id != "es":
        return []
    lenses_by_id = {l["id"]: l for l in json.loads((Path(web_dir) / "lenses.json").read_text())["lenses"]}
    world, census = load_interim("_world"), load_interim("ine_censo_agrario")
    areas = comarca_km2(load_interim("siane")["municipalities"], active().world_projection(world), census["comarca_of"])
    bad, notes = problems(lenses_by_id, world, census, areas)
    if bad:
        return [("FAIL", f"livestock lenses: {m}") for m in bad]
    return [("PASS", "livestock lenses: comarca densities × comarca areas add up to the census, main species match "
                     "their comarcas"),
            *(("NOTE", f"livestock lenses: {m}") for m in notes)]

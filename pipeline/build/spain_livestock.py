"""Spain's livestock lenses (group "Territorio"): how much stock each agricultural comarca keeps and which species
weighs most there, from the INE's Censo Agrario 2020 (pipeline/sources/es/censo_agrario.py).

* **Geography**: the agricultural comarca, the finest one the census publishes complete. A hex takes the comarca of
  its municipality (`world["county"]`, the rule spain_unciv's horses use). The municipal tables hide a quarter of the
  municipalities and swap data between nearby ones, so they are not used.
* **Livestock** (`livestock`): the comarca's livestock units (UGT) ÷ the area of its land hexes (each 1.5·√3·r² km²),
  the same value on all of them. `national` is Spain's: all the UGT shown ÷ the area of those comarcas' hexes.
* **Main livestock** (`livestock_main`): the species with the most UGT in the comarca, ties broken by the order of
  SPECIES; null where the comarca has no UGT.
* Ceuta and Melilla, whose cells INE hides, are null on both, with their reason as `null_label` and in the tooltip.
  Beehives and equines have no UGT coefficient and are left out.

The builder is spain.py, which calls `lenses()`; SOURCES go into its REQUIRES. `check()` is found by pipeline/check.py.
Rules: DECISIONS.md E151, F60.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, pct, tr
from ..core.store import load_interim
from ..countries import active
from ..sources.es.provinces import PROVINCES, display_name

SOURCES = ["ine_censo_agrario"]
GROUP = "land"
IDS = ("livestock", "livestock_main")
# The species with UGT, in the tie-break order: id of the interim file → (name, word in a sentence, colour).
SPECIES = {
    "bovino": (tr("Bovino", "Cattle"), tr("bovino", "cattle"), "#b0743c"),
    "ovino": (tr("Ovino", "Sheep"), tr("ovino", "sheep"), "#e6dcb8"),
    "caprino": (tr("Caprino", "Goats"), tr("caprino", "goats"), "#8a9a4a"),
    "porcino": (tr("Porcino", "Pigs"), tr("porcino", "pigs"), "#e8899c"),
    "aves": (tr("Aves", "Poultry"), tr("aves", "poultry"), "#e3c13b"),
    "conejas": (tr("Conejas madres", "Breeding rabbits"), tr("conejas madres", "breeding rabbits"), "#8e9ed4"),
}
UNIT = tr("UGT por km²", "livestock units (LU) per km²")
SHORT_UNIT = tr("UGT/km²", "LU/km²")
TOLERANCE = 0.001  # check(): Σ density × area may differ from Spain's UGT by this share (the 1-decimal rounding)
HIDDEN = tr("cifras ocultas por el INE", "figures withheld by INE")
NOTE = tr(
    "Censo Agrario 2020: el ganado del 30 de septiembre de 2020, cada explotación contada en su parcela más grande y "
    "por comarca agraria, porque el INE oculta un cuarto de los municipios. Las UGT pesan cada animal con el "
    "coeficiente del INE (vaca 1, oveja 0,1, pollo 0,007): miden cuánto ganado hay, no su bienestar ni lo que "
    "contamina. Los équidos y las colmenas no tienen UGT y quedan fuera.",
    "Censo Agrario 2020: livestock on 30 September 2020, each holding counted at its largest parcel and by agricultural "
    "comarca, because INE hides a quarter of the municipalities. Livestock units weigh each animal by INE's coefficient "
    "(cow 1, sheep 0.1, broiler 0.007): they measure how much stock there is, not its welfare or what it pollutes. "
    "Equines and beehives have no livestock units and are left out.")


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


def hex_area(grid: HexGrid) -> float:
    return 1.5 * math.sqrt(3) * grid.radius ** 2


def place(code: str, name: str) -> str:
    """'Terra Chá (Lugo)': the comarca and its province (comarca codes start with the province's)."""
    return f"{name} ({display_name(PROVINCES[code[:2]][1])})"


def share_text(by_species: dict[str, int], k: int) -> Text:
    """'bovino 81 %' / 'cattle 81%': the main species and its share of the comarca's UGT."""
    sp = list(SPECIES)[k]
    share = by_species[sp] / sum(by_species.values())
    return SPECIES[sp][1].map(lambda s, lang: f"{s} {pct(share, 0, lang)}")


def lenses(world: dict, grid: HexGrid) -> list[dict]:
    """The two livestock lenses on the interim world (`counties` are municipality codes)."""
    census = load_interim("ine_censo_agrario")
    cells = comarca_cells(world["counties"], world["county"], census["comarca_of"])
    area = hex_area(grid)
    size = len(world["owner"])
    density: list[float | None] = [None] * size
    main: list[int | None] = [None] * size
    labels: list[list[int] | None] = [None] * size
    names, main_names = [], []
    hidden, empty = [], []
    total_ugt = shown_hexes = 0
    for code, comarca in sorted(census["comarcas"].items()):
        hexes = cells.get(code)
        if not hexes:
            continue
        where = place(code, comarca["name"])
        k = len(names)
        if comarca["livestock"] is None:
            hidden.append(comarca["name"])
            names.append(f"{where}: " + HIDDEN)
            main_names.append(f"{where}: " + HIDDEN)
            value = category = None
        else:
            by_species = ugt(comarca["livestock"])
            total = sum(by_species.values())
            total_ugt, shown_hexes = total_ugt + total, shown_hexes + len(hexes)
            value = round(total / (len(hexes) * area), 1)
            category = main_species(by_species)
            if category is None:
                empty.append(comarca["name"])
                names.append(tr("{where}: 0 UGT/km²", "{where}: 0 LU/km²").format(where=where))
                main_names.append(tr("{where}: sin ganado censado", "{where}: no livestock in the census").format(
                    where=where))
            else:
                share = share_text(by_species, category)
                names.append(tr("{where}: {v} {unit}; {share}", "{where}: {v} {unit}; {share}").format(
                    where=where, v=Num(value, 1), unit=SHORT_UNIT, share=share))
                main_names.append(tr("{where}: {share} de las UGT", "{where}: {share} of the LU").format(
                    where=where, share=share))
        for c in hexes:
            density[c], main[c], labels[c] = value, category, [k]
    national = round(total_ugt / (shown_hexes * area), 1)
    reasons = ([tr("Sin ganado censado", "No livestock in the census")] if empty else []) + (
        [tr("Cifras ocultas por el INE ({names})", "Figures withheld by INE ({names})").format(names=", ".join(hidden))]
        if hidden else [])
    null_label = reasons[0] if len(reasons) == 1 else reasons[0] + "; " + reasons[1] if reasons else None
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
         "ramp": ["#15110a", "#3d2f1b", "#6a512d", "#9b763b", "#cfa14c", "#ffd56a"], "national": national,
         "description": how + tr(
             "Su valor son las unidades ganaderas (UGT) de la comarca divididas por la superficie de sus hexágonos "
             "({area} km² cada uno); en España, {spain}. Las UGT suman bovino, ovino, caprino, porcino, aves y conejas "
             "madres con los coeficientes del Reglamento (UE) 2018/1091. El tooltip da la comarca, su densidad y la "
             "especie con más UGT.",
             "Its value is the comarca's livestock units (LU) divided by the area of its hexes ({area} km² each); "
             "Spain: {spain}. The LU add up cattle, sheep, goats, pigs, poultry and breeding rabbits with the "
             "coefficients of Regulation (EU) 2018/1091. The tooltip gives the comarca, its density and the species "
             "with the most LU.").format(area=Num(area, 1), spain=Num(national, 1)),
         "values": density, "names": names, "labels": labels, **common},
        {"id": "livestock_main", "name": tr("Ganado principal", "Main livestock"), "icon": "l-livestock-main",
         "emoji": "🐖", "unit": tr("especie con más UGT en la comarca", "species with the most LU in the comarca"),
         "format": "category", "scale": "linear", "higher_is": "neutral", "categories": categories,
         "ramp": [c["color"] for c in categories], "domain": [0, len(categories) - 1], "hide_empty": True,
         "description": how + tr(
             "Su color es la especie con más unidades ganaderas (UGT) en la comarca; un empate va a la primera de la "
             "leyenda. En muchas comarcas ninguna llega a la mitad, así que el tooltip da qué parte de las UGT es suya.",
             "Its colour is the species with the most livestock units (LU) in the comarca; a tie goes to the first in "
             "the legend. In many comarcas none reaches half, so the tooltip gives its share of the LU."),
         "values": main, "names": main_names, "labels_from": "livestock", **common},
    ]


def problems(lenses_by_id: dict, world: dict, census: dict) -> tuple[list[str], list[str]]:
    """(what is wrong, what to note) with the two lenses of lenses.json, on the interim world and census."""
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
    cells = comarca_cells(world["counties"], world["county"], census["comarca_of"])
    wrong = [c for code, hexes in cells.items() for c in hexes
             if main[c] != (main_species(ugt(census["comarcas"][code]["livestock"]))
                            if census["comarcas"][code]["livestock"] else None)]
    if wrong:
        bad.append(f"livestock_main: {len(wrong)} hexes disagree with their comarca's main species (hex {wrong[0]})")
    spain = sum(sum(ugt(c["livestock"]).values()) for c in census["comarcas"].values() if c["livestock"])
    mapped = sum(v for v in density if isinstance(v, (int, float))) * hex_area(HexGrid(**world["grid"]))
    if abs(mapped - spain) > TOLERANCE * spain:
        bad.append(f"livestock: Σ density × area is {mapped:.0f} UGT, Spain's census {spain}")
    counts = Counter(v for v in main if v is not None)
    cats = lenses_by_id["livestock_main"]["categories"]
    return bad, [f"{len(cells)} comarcas on the map; main livestock hexes: "
                 + ", ".join(f"{cats[k]['id']} {counts[k]}" for k in range(n_cats))]


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has both livestock lenses in Land with a note, non-negative densities that add back up to the
    census's UGT, and each hex's main species that of its comarca. Nothing to check on another country's map."""
    if active().id != "es":
        return []
    lenses_by_id = {l["id"]: l for l in json.loads((Path(web_dir) / "lenses.json").read_text())["lenses"]}
    world = load_interim("_world")
    bad, notes = problems(lenses_by_id, world, load_interim("ine_censo_agrario"))
    if bad:
        return [("FAIL", f"livestock lenses: {m}") for m in bad]
    return [("PASS", "livestock lenses: densities add up to the census, main species match their comarcas"),
            *(("NOTE", f"livestock lenses: {m}") for m in notes)]

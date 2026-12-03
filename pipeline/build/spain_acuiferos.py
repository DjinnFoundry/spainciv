"""«Agua subterránea»: the status of the groundwater bodies of the hydrological plans 2022-2027 on Spain's hexes
(DECISIONS A136, A137, E383-E387).

* **Lens** (`lenses()`, called by spain.py): one categorical lens in the group "land". Each body's polygons
  (sources/es/miteco_masas_subterraneas.py) are projected and their area spread over the hexes (geo.polygon_cells,
  STEP_KM). A body counts for a land hex when its km² there are at least MIN_SHARE of the hex's land
  (lenses.land_km2), a convention of this map; bodies one above another count each. When none reaches it, the body
  that covers most of the hex counts alone. The category is the pair (any counted body in poor quantitative status, any
  in poor chemical status): good, chemical only, quantitative only, both. A land hex no body touches is null.
* **acuiferos.json** (`build()`): one lazy file for the lens's tooltip lines (`places_from`: `names`, one per body,
  and `labels`, the counted bodies of each hex, most km² first) and for the Land advisor's section (`districts`,
  `bodies` with their statuses, deadlines, confidence, km² and hexes). The map and the advisor load it through the
  same cached loadData, so it is one request (A136).

check() (A137) recomputes each hex's category from the file's labels and fails on any difference.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..core.geo import polygon_cells, ring_area
from ..core.hexgrid import HexGrid
from ..core.lang import Text, tr
from ..core.store import load_interim, write_web
from ..countries import active
from .lenses import land_km2
from .spain_daily import share_text

SOURCE = "miteco_masas_subterraneas"
SOURCES = [SOURCE]  # what spain.py needs for the lens
REQUIRES = ["_world", SOURCE]
FILE = "acuiferos"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
LENS_ID = "acuiferos"

STEP_KM = 0.5  # scanline step of polygon_cells (A94): a body of 1 km² gets four samples
MIN_SHARE = 0.25  # a body counts for a hex when it covers this share of the hex's land (E384, a convention)
MIN_COVER = 0.80  # check: share of the land hexes that must have a value
# Bodies that fall on no land hex of the map, by code (names repeat across districts), and why: check() prints a NOTE
# for each and fails on any other.
EXPLAINED = {
    "ES126MSBTES70LG005": "a valley mouth of 3 km² on La Gomera's coast, in a hex the map draws as sea",
    "ES110MSBT2101M4": "the island's 80 km² fall in six hexes, none of them land on the map",
}

# The four categories in the order of their index: (id, name, colour, description). Value = 2 × quantitative poor +
# chemical poor. Colours checked with the dataviz validator against the dark map (E383).
CATEGORIES = [
    ("bueno", tr("Buen estado", "Good status"), "#2fa496",
     tr("Las masas que cuentan en el hexágono están en buen estado cuantitativo y químico.",
        "The bodies that count in the hex are in good quantitative and chemical status.")),
    ("quimico", tr("Mal estado químico", "Poor chemical status"), "#9c63c2",
     tr("Al menos una masa incumple las normas de calidad del agua subterránea o tiene intrusión salina o de otro "
        "tipo; ninguna está en mal estado cuantitativo.",
        "At least one body breaks the groundwater quality standards or shows saline or other intrusion; none is in "
        "poor quantitative status.")),
    ("cuantitativo", tr("Mal estado cuantitativo", "Poor quantitative status"), "#dd7b2b",
     tr("Al menos una masa tiene una extracción a largo plazo mayor que el recurso disponible, o una extracción que "
        "daña los ríos y humedales ligados a ella o deja entrar agua salada; ninguna está en mal estado químico.",
        "At least one body has long-term extraction above the available resource, or extraction that harms the "
        "rivers and wetlands linked to it or lets salt water in; none is in poor chemical status.")),
    ("ambos", tr("Mal estado cuantitativo y químico", "Poor quantitative and chemical status"), "#b33736",
     tr("Hay masas en mal estado cuantitativo y en mal estado químico (la misma o dos distintas).",
        "There are bodies in poor quantitative status and in poor chemical status (the same one or two different "
        "ones).")),
]
STATUS_WORD = {"bueno": tr("bueno", "good"), "malo": tr("malo", "poor")}
NAME = tr("Agua subterránea", "Groundwater")
UNIT = tr("estado de las masas de agua subterránea", "status of the groundwater bodies")
NULL_LABEL = tr("Sin masa de agua subterránea delimitada", "No groundwater body delimited")
# A127: what it measures, and the lens that could be confused with it, by its written title (embalses.lens.name)
NOTE = tr("Estado de las masas de agua subterránea según los planes hidrológicos; el agua de los embalses está en "
          "«Embalses».",
          "Status of groundwater bodies in the hydrological plans; stored surface water is in “Reservoirs”.")
CREDIT = tr("Fuente: © Ministerio para la Transición Ecológica y el Reto Demográfico.",
            "Source: © Ministerio para la Transición Ecológica y el Reto Demográfico.")
# The map's tooltip joins a hex's lines with " · ", so a line uses none of its own.
LINE = tr("{name} ({district}): cuantitativo {quant}, químico {chem}",
          "{name} ({district}): quantitative {quant}, chemical {chem}")


def poor(body: dict) -> tuple[bool, bool]:
    return body["quant"] == "malo", body["chem"] == "malo"


def category(bodies: list[dict], counted: list[int]) -> int:
    """The category index of a hex from its counted bodies: 2 × any quantitative poor + any chemical poor."""
    q = any(poor(bodies[i])[0] for i in counted)
    c = any(poor(bodies[i])[1] for i in counted)
    return 2 * q + c


def body_cells(bodies: list[dict], proj, grid: HexGrid, step_km: float = STEP_KM) -> tuple[list[dict], list[float]]:
    """(per body, {cell: km²} of it; per body, its area in km² measured on the map, which is equal-area)."""
    cells, areas = [], []
    for b in bodies:
        rings = [[proj(lon, lat) for lon, lat in r] for r in b["rings"]]
        area = abs(sum(ring_area(r) for r in rings))
        areas.append(area)
        cells.append(polygon_cells(rings, area, grid, step_km))
    return cells, areas


def assign(cells: list[dict], land: list[float]) -> tuple[list, list[int], Counter]:
    """(labels, fallbacks, touched): per hex, the bodies that count for it, most km² first (None where no body touches
    the land hex); the hexes where no body reached MIN_SHARE and the largest one counts alone; and per body, the land
    hexes it touches at all. `land` is each hex's land km², 0 off land."""
    per_cell: list[dict[int, float]] = [{} for _ in land]
    for i, by_cell in enumerate(cells):
        for c, km2 in by_cell.items():
            if land[c] > 0:
                per_cell[c][i] = km2
    labels: list = [None] * len(land)
    fallbacks = []
    for c, km2 in enumerate(per_cell):
        if not km2:
            continue
        ranked = sorted(km2, key=lambda i: (-km2[i], i))
        counted = [i for i in ranked if km2[i] >= MIN_SHARE * land[c]]
        if not counted:
            counted = ranked[:1]
            fallbacks.append(c)
        labels[c] = counted
    return labels, fallbacks, Counter(i for km2 in per_cell for i in km2)


def compute(world: dict, proj, grid: HexGrid, data: dict) -> dict:
    """Everything the lens and the file need: values, labels, km² and hexes per body, fallbacks."""
    bodies = data["bodies"]
    if unknown := [b["code"] for b in bodies if b["quant"] is None or b["chem"] is None]:
        raise ValueError(f"{SOURCE}: bodies of unknown status {unknown[:5]}: the lens has no category for them; "
                         "add one (E383) before building")
    owner, samples = world["owner"], world["county_samples"]
    land = [land_km2(grid, s) if o >= 0 else 0.0 for s, o in zip(samples, owner)]
    cells, areas = body_cells(bodies, proj, grid)
    labels, fallbacks, touched = assign(cells, land)
    values = [None if ls is None else category(bodies, ls) for ls in labels]
    hexes = Counter(i for ls in labels if ls for i in ls)
    return {"values": values, "labels": labels, "areas": areas, "hexes": [hexes[i] for i in range(len(bodies))],
            "touched": [touched[i] for i in range(len(bodies))], "fallbacks": fallbacks}


def district_text(d: dict) -> Text:
    return tr(d["es"], d["en"])


def names(data: dict) -> list[Text]:
    """The tooltip line of each body, in the order of `bodies`."""
    return [LINE.format(name=b["name"], district=district_text(data["districts"][b["district"]]),
                        quant=STATUS_WORD[b["quant"]], chem=STATUS_WORD[b["chem"]]) for b in data["bodies"]]


def years(bodies: list[dict]) -> tuple[int, int, str]:
    """(first year, last year, the most frequent value) of the assessment years or periods of both statuses."""
    all_years = [b[k] for b in bodies for k in ("quant_year", "chem_year")]
    ends = [int(y) for v in all_years for y in v.split("-")]
    return min(ends), max(ends), Counter(all_years).most_common(1)[0][0]


def lens(data: dict, computed: dict, owner: list[int]) -> dict:
    values, bodies = computed["values"], data["bodies"]
    land = sum(o >= 0 for o in owner)
    held = sum(v is not None for v in values)
    first, last, mode = years(bodies)
    q = sum(poor(b)[0] for b in bodies)
    c = sum(poor(b)[1] for b in bodies)
    description = tr(
        "Estado de las {n} masas de agua subterránea de los planes hidrológicos del tercer ciclo ({plan}), según la "
        "capa del Ministerio para la Transición Ecológica actualizada el 15 de junio de 2025. Una masa está en mal "
        "estado cuantitativo cuando la extracción a largo plazo supera el recurso disponible, o cuando daña los ríos y "
        "humedales ligados a ella o deja entrar agua salada ({q} de {n}); en mal estado químico, cuando el agua "
        "incumple las normas de calidad o tiene intrusión salina o de otro tipo ({c} de {n}; RD 907/2007, art. 3). "
        "Cada estado se evaluó en un año o un periodo entre {first} y {last}; el más frecuente, {mode}. "
        "Una masa cuenta en un hexágono si ocupa al menos el {share} de su tierra (convención de este mapa); si "
        "ninguna llega, cuenta la que más ocupa. Hay masas superpuestas, unas encima de otras a distinta profundidad, "
        "y cada una cuenta. El hexágono toma el peor estado cuantitativo y el peor químico de las masas que cuentan, "
        "por separado: «{both}» puede venir de dos masas distintas. Los planes dejan fuera de toda masa parte del "
        "territorio ({null} de los hexágonos de tierra): «{none}». "
        "Pasa el ratón por un hexágono para ver sus masas. ",
        "Status of the {n} groundwater bodies of the third-cycle hydrological plans ({plan}), from the Ministry for "
        "the Ecological Transition's layer updated on 15 June 2025. A body is in poor quantitative status when "
        "long-term extraction exceeds the available resource, or harms the rivers and wetlands linked to it or lets "
        "salt water in ({q} of {n}); in poor chemical status when the water breaks the quality standards or shows "
        "saline or other intrusion ({c} of {n}; RD 907/2007, art. 3). Each status was assessed in a year or a period "
        "between {first} and {last}; the most frequent, {mode}. A body counts in a hex when it covers at least "
        "{share} of the hex's land (a convention of this map); when none does, the one that covers most counts. Some "
        "bodies lie one above another at different depths, and each counts. The hex takes the worst quantitative and "
        "the worst chemical status of the bodies that count, separately: “{both}” can come from two different bodies. "
        "The plans leave part of the land outside every body ({null} of the land hexes): “{none}”. Hover a hex to see "
        "its bodies. ",
    ).format(both=CATEGORIES[3][1], none=NULL_LABEL, n=len(bodies), plan=data["plan"], q=q, c=c, first=str(first),
             last=str(last), mode=mode,
             share=share_text(MIN_SHARE, 0), null=share_text(1 - held / land, 0)) + CREDIT
    return {
        "id": LENS_ID, "group": "land", "name": NAME, "icon": None, "emoji": "⛲", "unit": UNIT,
        "format": "category", "scale": "linear", "domain": [0, len(CATEGORIES) - 1],
        "ramp": [color for _, _, color, _ in CATEGORIES], "higher_is": "neutral", "source": SOURCE,
        "categories": [{"id": i, "name": name, "color": color, "description": desc}
                       for i, name, color, desc in CATEGORIES],
        "null_label": NULL_LABEL, "touch_details": True, "note": NOTE, "description": description,
        "values": values, "places_from": FILE,
    }


def lenses(world: dict, proj, grid: HexGrid) -> list[dict]:
    """[the groundwater lens]."""
    data = load_interim(SOURCE)
    computed = compute(world, proj, grid, data)
    shown = Counter(computed["values"])
    print(f"    groundwater: " + ", ".join(f"{CATEGORIES[k][0]} {shown[k]}" for k in range(len(CATEGORIES)))
          + f", null on land {sum(v is None and o >= 0 for v, o in zip(computed['values'], world['owner']))}; "
          f"{len(computed['fallbacks'])} hexes by the largest body")
    return [lens(data, computed, world["owner"])]


def doc(data: dict, computed: dict) -> dict:
    """acuiferos.json (docs/DATA_CONTRACTS.md)."""
    keys = ("code", "name", "district", "quant", "chem", "quant_conf", "quant_target")  # what the advisor reads
    return {
        "version": 1, "plan": data["plan"], "updated": data["updated"],
        "names": names(data), "labels": computed["labels"],
        "districts": {code: district_text(d) for code, d in sorted(data["districts"].items())},
        "bodies": [{**{k: b[k] for k in keys}, "km2": round(computed["areas"][i], 1), "hexes": computed["hexes"][i],
                    "land_hexes": computed["touched"][i]}
                   for i, b in enumerate(data["bodies"])],
    }


def build() -> None:
    world = load_interim("_world")
    data = load_interim(SOURCE)
    computed = compute(world, active().world_projection(world), HexGrid(**world["grid"]), data)
    out = doc(data, computed)
    write_web(f"{FILE}.json", out)
    print(f"    {FILE}.json: {len(out['bodies'])} bodies, {sum(h > 0 for h in computed['hexes'])} on some land hex")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """The lens and acuiferos.json agree (A137). Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    web = Path(web_dir)
    by_id = {l["id"]: l for l in json.loads((web / "lenses.json").read_text())["lenses"]}
    if LENS_ID not in by_id:
        return [("FAIL", f"{LENS_ID}: lens missing from lenses.json")]
    path = web / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_acuiferos)")]
    owner = json.loads((web / "world.json").read_text())["owner"]
    data = load_interim(SOURCE)
    return check_doc(by_id[LENS_ID], json.loads(path.read_text()), owner, data["bodies"])


def check_doc(lens: dict, doc: dict, owner: list[int], interim_bodies: list[dict]) -> list[tuple[str, str]]:
    bad, out = [], []
    ids = [c["id"] for c in lens.get("categories", [])]
    if ids != [c[0] for c in CATEGORIES]:
        bad.append(f"categories {ids}, expected {[c[0] for c in CATEGORIES]}")
    values, labels, bodies = lens["values"], doc["labels"], doc["bodies"]
    if not len(values) == len(labels) == len(owner):
        return [("FAIL", f"{LENS_ID}: {len(values)} values and {len(labels)} labels for {len(owner)} hexes")]
    if out_of := [c for c, v in enumerate(values) if v is not None and not (isinstance(v, int) and 0 <= v <= 3)]:
        bad.append(f"{len(out_of)} values outside 0..3 ({out_of[:5]})")
    if off := [c for c, (v, ls) in enumerate(zip(values, labels)) if (v is None) != (not ls)]:
        bad.append(f"{len(off)} hexes with labels and no value or a value and no labels ({off[:5]})")
    if wet := [c for c, v in enumerate(values) if v is not None and owner[c] < 0]:
        bad.append(f"{len(wet)} values off land ({wet[:5]})")
    if not bad:
        if wrong := [c for c, (v, ls) in enumerate(zip(values, labels)) if ls and v != category(bodies, ls)]:
            bad.append(f"{len(wrong)} hexes whose category is not that of their bodies ({wrong[:5]})")
        per = Counter(i for ls in labels if ls for i in ls)
        if miscounted := [b["name"] for i, b in enumerate(bodies) if b["hexes"] != per[i] or b["land_hexes"] < per[i]]:
            bad.append(f"{len(miscounted)} bodies whose hexes are not those of the labels ({miscounted[:5]})")
    if len(doc.get("names", [])) != len(bodies):
        bad.append(f"{len(doc.get('names', []))} tooltip lines for {len(bodies)} bodies")
    counts = lambda bs: (sum(b["quant"] == "malo" for b in bs), sum(b["chem"] == "malo" for b in bs), len(bs))
    if counts(bodies) != counts(interim_bodies):
        bad.append(f"poor bodies (quantitative, chemical, all) {counts(bodies)}, the interim {counts(interim_bodies)}")
    land = sum(o >= 0 for o in owner)
    held = sum(v is not None for v in values)
    if held < MIN_COVER * land:
        bad.append(f"{held} of {land} land hexes with a value, under {MIN_COVER:.0%}")
    nowhere = [b for b in bodies if not b["land_hexes"]]
    for b in nowhere:
        if b["code"] in EXPLAINED:
            out.append(("NOTE", f"{LENS_ID}: {b['name']} ({b['code']}) falls on no land hex: {EXPLAINED[b['code']]}"))
    if new := [f"{b['name']} ({b['code']})" for b in nowhere if b["code"] not in EXPLAINED]:
        bad.append(f"bodies on no land hex and not in EXPLAINED: {new}")
    if gone := [f"{b['name']} ({b['code']})" for b in bodies if b["code"] in EXPLAINED and b["land_hexes"]]:
        bad.append(f"EXPLAINED bodies now on a land hex (drop them): {gone}")
    if bad:
        return out + [("FAIL", f"{LENS_ID}: {m}") for m in bad]
    shown = Counter(v for v in values if v is not None)
    return out + [("PASS", f"{LENS_ID}: {held} of {land} land hexes ({held / land:.0%}) with a status: "
                           + ", ".join(f"{ids[k]} {shown[k]}" for k in range(len(ids)))
                           + f"; {sum(b['hexes'] > 0 for b in bodies)} of {len(bodies)} bodies set some hex, "
                           f"{sum(b['land_hexes'] > 0 and not b['hexes'] for b in bodies)} more touch land without "
                           f"reaching {MIN_SHARE:.0%} of a hex")]

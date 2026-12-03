"""«Del olivo a la botella»: the olive oil chain of each province in three steps, each from its own source and year
(DECISIONS A156, E425-E427):

1. the grove: hectares of olive grove, Censo Agrario 2020 (ine_censo_cultivos, «1.3.7 Olivar»), the sum of the
   province's agricultural comarcas (a comarca code's first two digits are its INE province);
2. the mill: the mills, the oil they made and the bottlers in the campaign (simo_aceite), by SIMO unit: a province, or
   a group SIMO reports together («TODAS», «OTRAS»);
3. abroad: olive oil (NC 1509) shipped out of Spain from the province of origin over the same campaign
   (aeat_comercio_exterior_territorial), EU included.

* **Lens** (`lenses()`, called by spain.py): one categorical lens in the group "land", one value and one tooltip line
  per province (`values_by` / `labels_by: "state"`, as the surname lenses), because lenses.json is close to its size
  budget. The value is a category of tonnes shipped abroad ÷ tonnes milled, both of the campaign; the thresholds (½, 2
  and the 1,000 t floor) are conventions of this map (`category`). A province in a SIMO group takes its group's figures
  and category.
* **aceite.json** (`build()`): one lazy file for the Commerce advisor's section, with every unit, every province and
  Spain's figures, and the cross-check of the two export totals.

check() recomputes each province's category from the file and fails on any difference.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..core.lang import Num, Text, and_list, tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.provinces import COMMUNITY_NAMES, PROVINCES, display_name
from .spain_daily import share_text

SIMO, AEAT, CENSUS = "simo_aceite", "aeat_comercio_exterior_territorial", "ine_censo_cultivos"
SOURCES = [SIMO, AEAT, CENSUS]  # what spain.py needs for the lens
REQUIRES = ["_world", *SOURCES]
FILE = "aceite"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
LENS_ID = "aceite_cadena"
OLIVE = "1.3.7 Olivar"
CENSUS_YEAR = 2020

# E425: the category thresholds, conventions of this map.
LOW, HIGH = 0.5, 2.0  # tonnes shipped abroad per tonne milled
LITTLE_T = 1000.0  # a unit that milled and shipped less than this each is «Poco aceite»
EXPORT_GAP = 0.03  # check(): the AEAT and SIMO export totals may differ by this share before a WARN

# The four categories in the order of their index: (id, name, colour, description). The palette of E383, validated with
# the dataviz validator on the dark map against the sea and the grey of land without a value, all pairs (E425).
CATEGORIES = [
    ("muele", tr("Muele más de lo que vende fuera", "Mills more than it ships abroad"), "#2fa496",
     tr("Sale al extranjero menos de media tonelada de aceite por cada tonelada que muelen sus almazaras.",
        "Less than half a tonne of oil goes abroad for each tonne its mills make.")),
    ("parecido", tr("Parecido", "About as much"), "#9c63c2",
     tr("Sale al extranjero entre media y dos toneladas por cada tonelada molida.",
        "Between half a tonne and two tonnes go abroad for each tonne milled.")),
    ("vende", tr("Vende fuera más de lo que muele", "Ships abroad more than it mills"), "#dd7b2b",
     tr("Sale al extranjero el doble o más de lo que muelen sus almazaras: aceite molido en otra provincia que aquí "
        "se envasa o se refina.",
        "Twice or more what its mills make goes abroad: oil milled in another province that is bottled or refined "
        "here.")),
    ("poco", tr("Poco aceite", "Little oil"), "#b33736",
     tr("Molió menos de 1.000 toneladas y sacó al extranjero menos de 1.000.",
        "It milled under 1,000 tonnes and shipped under 1,000 abroad.")),
]
NAME = tr("Del olivo a la botella", "From grove to bottle")
UNIT = tr("aceite que sale al extranjero frente al que se muele", "oil shipped abroad against oil milled")
NULL_LABEL = tr("Ni almazaras ni exportaciones de aceite", "Neither mills nor olive oil exports")
NOTE = tr(
    "La provincia de una exportación es donde el aceite se elaboró o transformó por última vez (BOE-A-2022-1361, "
    "4.1.2.3): el aceite envasado o refinado cuenta en la provincia de la envasadora. El aceite a granel viaja entre "
    "provincias antes de envasarse. Las ventas dentro de España no están en estas cifras, así que poca exportación no "
    "quiere decir que el aceite se quede en la provincia.",
    "The province of an export is where the oil was last made or processed (BOE-A-2022-1361, 4.1.2.3): bottled or "
    "refined oil counts in the bottler's province. Bulk oil moves between provinces before bottling. Sales inside Spain "
    "are not in these figures, so a low ratio does not mean the oil stays in the province.")
CREDIT = tr("Fuentes: SIMO (Ministerio de Agricultura, Pesca y Alimentación), Agencia Tributaria e INE.",
            "Sources: SIMO (Ministry of Agriculture, Fisheries and Food), Agencia Tributaria and INE.")
# The map's tooltip joins a hex's lines with " · ", so a line uses none of its own.
GROVE = tr("{name}: {ha} ha de olivar (censo {year})", "{name}: {ha} ha of olive grove ({year} census)")
GROVE_NONE = tr("{name}: olivar sin dato publicado (censo {year})", "{name}: no published olive grove figure ({year} census)")
MILL = tr("; {mills} almazaras molieron {milled} t en la campaña {campaign}; {bottlers} envasadoras",
          "; {mills} mills made {milled} t in the {campaign} campaign; {bottlers} bottlers")
MILL_GROUP = tr("; cifras del SIMO para {group}, en un solo grupo: {mills} almazaras molieron {milled} t en la "
                "campaña {campaign}; {bottlers} envasadoras",
                "; SIMO figures for {group}, as one group: {mills} mills made {milled} t in the {campaign} campaign; "
                "{bottlers} bottlers")
NO_MILL = tr("; ninguna almazara registrada en el SIMO en la campaña {campaign}",
             "; no mill registered in SIMO in the {campaign} campaign")
OUT = tr("; salieron al extranjero {exported} t", "; {exported} t went abroad")
OUT_GROUP = tr("; salieron al extranjero {exported} t desde {name} y {group_exported} t desde todo el grupo",
               "; {exported} t went abroad from {name} and {group_exported} t from the whole group")
RATIO = tr(", {ratio} por cada tonelada molida", ", {ratio} for each tonne milled")


def category(milled_t: float | None, exported_t: float | None) -> int | None:
    """E425: the category index of a unit from its tonnes milled and shipped abroad (None counts as 0); None when it
    has neither."""
    m, e = milled_t or 0.0, exported_t or 0.0
    if m == 0 and e == 0:
        return None
    if m < LITTLE_T and e < LITTLE_T:
        return 3
    if m == 0:
        return 2
    r = e / m
    return 2 if r >= HIGH else 0 if r < LOW else 1


def ratio(milled_t: float, exported_t: float) -> float | None:
    """Tonnes shipped abroad per tonne milled, two decimals; None under LITTLE_T milled, where a few tonnes more or
    less swing it by hundreds (Galicia milled 7 t)."""
    return round(exported_t / milled_t, 2) if milled_t >= LITTLE_T else None


def tons(x: float) -> Num:
    """Tonnes as a tooltip writes them: whole, with one decimal under 10 (Ceuta's 0.2 t is not 0)."""
    return Num(x, 1 if 0 < x < 10 else 0)


def province_name(code: str) -> str:
    return display_name(PROVINCES[code][1])


def olive_ha(census: dict) -> dict[str, float | None]:
    """Hectares of olive grove by province: the sum of its comarcas (a missing label is 0 ha; a province INE hides,
    Ceuta and Melilla, is None)."""
    out: dict[str, float | None] = {}
    for code, c in census["comarcas"].items():
        prov = code[:2]
        if not c["ha"]:
            out.setdefault(prov, None)
            continue
        out[prov] = (out.get(prov) or 0.0) + (c["ha"].get(OLIVE) or 0.0)
    return out


def unit_name(u: dict) -> Text:
    if not u["grouped"]:
        return province_name(u["provinces"][0])
    community = COMMUNITY_NAMES[u["community"]]
    if u["grouped"] == "todas":
        return tr("{c} (todas sus provincias)", "{c} (all its provinces)").format(c=community)
    return tr("{c}: {p}", "{c}: {p}").format(c=community, p=and_list([province_name(p) for p in u["provinces"]]))


def make_doc(simo: dict, aeat: dict, census: dict) -> dict:
    """aceite.json (docs/DATA_CONTRACTS.md) from the three interims."""
    ha = olive_ha(census)
    exports = aeat["provinces"]
    units = []
    for u in simo["units"]:
        provs = u["provinces"]
        has = [ha.get(p) for p in provs]
        exported = round(sum(exports.get(p, {}).get("olive_t", 0.0) for p in provs), 1)
        units.append({
            "name": unit_name(u), "community": u["community"], "provinces": provs, "grouped": bool(u["grouped"]),
            "mills": u["mills"], "milled_t": u["milled_t"], "bottlers": u["bottlers"],
            "olive_ha": None if any(h is None for h in has) else round(sum(has)),
            "exported_t": exported,
            "exported_eur": round(sum(exports.get(p, {}).get("olive_eur", 0.0) for p in provs)),
            "ratio": ratio(u["milled_t"], exported), "category": category(u["milled_t"], exported),
        })
    unit_of = {p: k for k, u in enumerate(units) for p in u["provinces"]}
    provinces = {}
    for code in PROVINCES:
        e = exports.get(code, {})
        exported = round(e.get("olive_t", 0.0), 1)
        k = unit_of.get(code)
        provinces[code] = {"unit": k, "olive_ha": None if ha.get(code) is None else round(ha[code]),
                           "exported_t": exported, "exported_eur": round(e.get("olive_eur", 0.0)),
                           "category": units[k]["category"] if k is not None else category(None, exported)}
    s, a = simo["spain"], aeat["spain"]
    spain = {"mills": s["mills"], "milled_t": s["milled_t"], "bottlers": s["bottlers"],
             "bottlers_large": s["bottlers_large"], "operators": s["operators"],
             "cooperative_t": s["cooperative_t"], "industrial_t": s["industrial_t"],
             "olive_ha": round(sum(h for h in ha.values() if h is not None)),
             "olive_ha_census_year": CENSUS_YEAR,
             "exported_t": round(a["olive_t"], 1), "exported_eur": round(a["olive_eur"]),
             "exported_t_simo": s["exported_t"], "unassigned_t": round(aeat["unassigned_t"], 1),
             "pomace_exported_t": round(a["pomace_t"], 1),
             "exported_by_cn8": {k: round(v, 1) for k, v in a["olive_by_cn8"].items()}}
    return {"version": 1, "campaign": simo["campaign"], "simo_updated": simo["updated"],
            "exports_window": aeat["window"], "exports_definitive_through": aeat["definitive_through"],
            "exports_updated": aeat["updated"], "units": units, "provinces": provinces, "spain": spain}


def tooltip(code: str, doc: dict) -> Text:
    """The lens's line of a province: its grove, its mills (or its group's), and what went abroad."""
    p = doc["provinces"][code]
    name = province_name(code)
    grove = (GROVE.format(name=name, ha=p["olive_ha"], year=str(CENSUS_YEAR)) if p["olive_ha"] is not None
             else GROVE_NONE.format(name=name, year=str(CENSUS_YEAR)))
    if p["unit"] is None:
        return grove + NO_MILL.format(campaign=doc["campaign"]) + OUT.format(exported=tons(p["exported_t"]))
    u = doc["units"][p["unit"]]
    fields = {"mills": u["mills"], "milled": tons(u["milled_t"]), "campaign": doc["campaign"],
              "bottlers": u["bottlers"]}
    if u["grouped"]:
        line = grove + MILL_GROUP.format(group=u["name"], **fields) + OUT_GROUP.format(
            exported=tons(p["exported_t"]), name=name, group_exported=tons(u["exported_t"]))
    else:
        line = grove + MILL.format(**fields) + OUT.format(exported=tons(u["exported_t"]))
    return line + (RATIO.format(ratio=Num(u["ratio"], 2)) if u["ratio"] is not None else "")


def description(doc: dict) -> Text:
    s = doc["spain"]
    gap = s["exported_t"] / s["exported_t_simo"] - 1
    return tr(
        "Tres pasos de la cadena del aceite de oliva en cada provincia, cada uno de su fuente y su año. El olivar, en "
        "hectáreas del Censo Agrario {year} del INE (dónde están los olivos, en la categoría «Olivar» de la lente "
        "«Cultivos»). Las almazaras y el aceite que molieron en la campaña {campaign} (octubre a septiembre), del "
        "SIMO, el sistema de información de los mercados oleícolas del Ministerio de Agricultura; el SIMO cuenta "
        "juntas algunas provincias (Galicia, País Vasco y parte de Castilla y León), que toman la cifra del grupo. Y "
        "el aceite de oliva (NC 1509) que salió al extranjero, Unión Europea incluida, en los mismos meses, de los "
        "ficheros de comercio exterior de la Agencia Tributaria por provincia de origen; el orujo (NC 1510) va aparte. "
        "El color compara las toneladas que salen al extranjero con las que se muelen: menos de la mitad, «{c0}»; "
        "el doble o más, «{c2}»; en medio, «{c1}». Por debajo de 1.000 toneladas molidas y 1.000 exportadas, «{c3}». "
        "Los cortes son convenciones de este mapa. La suma de la Agencia Tributaria ({aeat} t) queda a {gap} del "
        "balance del SIMO ({simo} t). ",
        "Three steps of the olive oil chain in each province, each from its own source and year. The grove, in "
        "hectares from INE's {year} Agricultural Census (where the trees are: the “Olive groves” category of the "
        "“Crops” lens). The mills and the oil they made in the {campaign} campaign (October to September), from SIMO, "
        "the Ministry of Agriculture's olive oil market information system; SIMO counts some provinces together "
        "(Galicia, the Basque Country and part of Castile and León), which take the group's figure. And the olive oil "
        "(CN 1509) shipped abroad, EU included, over the same months, from the Agencia Tributaria's foreign trade files "
        "by province of origin; pomace oil (CN 1510) is left apart. The colour compares the tonnes shipped abroad with "
        "the tonnes milled: under half, “{c0}”; twice or more, “{c2}”; in between, “{c1}”. Under 1,000 tonnes milled "
        "and 1,000 shipped, “{c3}”. The cut-offs are conventions of this map. The Agencia Tributaria's sum ({aeat} t) "
        "is {gap} off SIMO's balance ({simo} t). ",
    ).format(year=str(CENSUS_YEAR), campaign=doc["campaign"], aeat=Num(s["exported_t"], 0),
             simo=Num(s["exported_t_simo"], 0), gap=share_text(abs(gap), 1),
             **{f"c{k}": c[1] for k, c in enumerate(CATEGORIES)}) + CREDIT


def province_codes(world: dict) -> list[str]:
    return [s["fips"] if isinstance(s, dict) else s for s in world["states"]]


def lens(world: dict, doc: dict) -> dict:
    codes = province_codes(world)
    owner = world["owner"]
    per_state = [doc["provinces"][c]["category"] for c in codes]
    return {
        "id": LENS_ID, "group": "land", "name": NAME, "icon": None, "emoji": "🫒", "unit": UNIT,
        "format": "category", "scale": "linear", "domain": [0, len(CATEGORIES) - 1],
        "ramp": [color for _, _, color, _ in CATEGORIES], "higher_is": "neutral", "source": SIMO,
        "also_sources": [AEAT, CENSUS],
        "categories": [{"id": i, "name": name, "color": color, "description": desc}
                       for i, name, color, desc in CATEGORIES],
        "null_label": NULL_LABEL, "touch_details": True, "note": NOTE, "description": description(doc),
        "values": [per_state[o] if o >= 0 else None for o in owner],  # spain.py writes them per province
        "values_by": "state", "labels_by": "state", "names": [tooltip(c, doc) for c in codes],
    }


def load_doc() -> dict:
    return make_doc(load_interim(SIMO), load_interim(AEAT), load_interim(CENSUS))


def lenses(world: dict, doc: dict | None = None) -> list[dict]:
    """[the olive oil chain lens]. `world` is the _world interim."""
    doc = load_doc() if doc is None else doc
    shown = Counter(p["category"] for p in doc["provinces"].values())
    print("    olive oil chain: " + ", ".join(f"{CATEGORIES[k][0]} {shown[k]}" for k in range(len(CATEGORIES)))
          + f", null {shown[None]}")
    return [lens(world, doc)]


def build() -> None:
    doc = load_doc()
    write_web(f"{FILE}.json", doc)
    print(f"    {FILE}.json: {len(doc['units'])} SIMO units, {doc['spain']['exported_t']:,.0f} t exported")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """The lens and aceite.json agree. Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    web = Path(web_dir)
    path = web / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json not built (run: build spain_aceite)")]
    by_id = {l["id"]: l for l in json.loads((web / "lenses.json").read_text())["lenses"]}
    if LENS_ID not in by_id:
        return [("FAIL", f"{LENS_ID}: lens missing from lenses.json")]
    world = json.loads((web / "world.json").read_text())
    return check_doc(by_id[LENS_ID], json.loads(path.read_text()), province_codes(world), world["owner"])


def check_doc(lens: dict, doc: dict, codes: list[str], owner: list[int]) -> list[tuple[str, str]]:
    """`codes`: the INE code of each world.json state; `owner`: each hex's state (a state without hexes has no
    value on the map)."""
    mapped = set(owner)
    bad, out = [], []
    ids = [c["id"] for c in lens.get("categories", [])]
    if ids != [c[0] for c in CATEGORIES]:
        bad.append(f"categories {ids}, expected {[c[0] for c in CATEGORIES]}")
    if lens.get("domain") != [0, len(CATEGORIES) - 1] or lens.get("ramp") != [c[2] for c in CATEGORIES] \
            or lens.get("format") != "category" or lens.get("values_by") != "state":
        bad.append("not a categorical lens with one value per province (format, domain, ramp, values_by)")
    values = lens.get("values", [])
    if len(values) != len(codes) or len(lens.get("names", [])) != len(codes):
        return [("FAIL", f"{LENS_ID}: {len(values)} values and {len(lens.get('names', []))} lines for "
                         f"{len(codes)} provinces")]
    if out_of := [codes[k] for k, v in enumerate(values) if v is not None and not (isinstance(v, int) and 0 <= v <= 3)]:
        bad.append(f"values outside 0..3 in {out_of}")
    units, provinces = doc["units"], doc["provinces"]
    for k, u in enumerate(units):
        if u["category"] != category(u["milled_t"], u["exported_t"]):
            bad.append(f"unit {k} ({u['provinces']}): category {u['category']}, its figures give "
                       f"{category(u['milled_t'], u['exported_t'])}")
        if u["grouped"]:
            summed = round(sum(provinces[p]["exported_t"] for p in u["provinces"]), 1)
            if abs(summed - u["exported_t"]) > 0.2:
                bad.append(f"group {u['provinces']}: exported {u['exported_t']} t, its provinces {summed} t")
    for k, (code, v) in enumerate(zip(codes, values)):
        p = provinces[code]
        want = units[p["unit"]]["category"] if p["unit"] is not None else category(None, p["exported_t"])
        if (v != want and (v is not None or k in mapped)) or p["category"] != want:
            bad.append(f"{code}: value {v}, file {p['category']}, its unit's figures give {want}")
        if p["unit"] is not None and code not in units[p["unit"]]["provinces"]:
            bad.append(f"{code}: not in its unit {p['unit']}")
    s = doc["spain"]
    gap = s["exported_t"] / s["exported_t_simo"] - 1 if s["exported_t_simo"] else None
    if gap is None or abs(gap) > EXPORT_GAP:
        out.append(("WARN", f"{LENS_ID}: AEAT exports {s['exported_t']:,.0f} t against SIMO's {s['exported_t_simo']:,.0f} "
                            f"t ({gap:+.1%})" if gap is not None else f"{LENS_ID}: SIMO gives no exports"))
    if bad:
        return out + [("FAIL", f"{LENS_ID}: {m}") for m in bad[:10]]
    shown = Counter(values)
    return out + [("PASS", f"{LENS_ID}: {len(codes)} provinces, "
                           + ", ".join(f"{ids[k]} {shown[k]}" for k in range(len(ids)))
                           + f", none {shown[None]}; {len(units)} SIMO units; exports AEAT/SIMO {gap:+.1%}")]

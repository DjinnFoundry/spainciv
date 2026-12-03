"""«Del olivo a la botella»: the olive oil chain of each province in three steps, each from its own source and year
(DECISIONS A156, E425-E427):

1. the grove: hectares of olive grove, Censo Agrario 2020 (ine_censo_cultivos, «1.3.7 Olivar»), the sum of the
   province's agricultural comarcas (a comarca code's first two digits are its INE province);
2. the mill: the mills, the oil they made (tonnes of oil, not of olives) and the bottlers in the campaign
   (simo_aceite), by SIMO unit: a province, or a group SIMO reports together («TODAS», «OTRAS»);
3. abroad: olive oil (NC 1509) shipped out of Spain from the province of origin over the same campaign
   (aeat_comercio_exterior_territorial), EU included.

* **Lens** (`lenses()`, called by spain.py): one categorical lens in the group "land", one value and one tooltip line
  per province (`values_by` / `labels_by: "state"`, as the surname lenses). The value is a category of tonnes shipped
  abroad ÷ tonnes of oil made, both of the campaign; the thresholds (½, 2 and the 1,000 t floor) are conventions of
  this map (`category`). A province in a SIMO group takes the category its own exports give with the group's oil as a
  ceiling on its own, and the group's only when that ceiling cannot decide (`province_category`).
* **aceite.json** (`build()`): one lazy file for the Commerce advisor's section, with every unit, every province and
  Spain's figures, and the cross-check of the two export totals.

check() recomputes each province's category from the file and fails on any difference.
"""

from __future__ import annotations

import json
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from ..core.lang import Num, Text, and_list, tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.aeat_comercio_exterior_territorial import definitive_due
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES, PROVINCES, display_name
from . import lens_files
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
LOW, HIGH = 0.5, 2.0  # tonnes shipped abroad per tonne of oil made
LITTLE_T = 1000.0  # a unit that made and shipped less than this each is «Poco aceite»
EXPORT_GAP = 0.03  # check(): the AEAT and SIMO export totals may differ by this share before a WARN

# The four categories in the order of their index: (id, name, colour, description). The three ratio classes are the
# palette of E383; «Poco aceite» is a muted olive grey, so the eye goes to the three that compare (E425, validated with
# the dataviz validator on the dark map against the sea and the grey of land without a value).
CATEGORIES = [
    ("produce", tr("Sale fuera menos de la mitad de lo que produce", "Ships abroad under half of what it makes"),
     "#2fa496",
     tr("Sale al extranjero menos de media tonelada de aceite por cada tonelada que producen sus almazaras.",
        "Less than half a tonne of oil goes abroad for each tonne its mills make.")),
    ("parecido", tr("Sale fuera entre la mitad y el doble", "Ships abroad between half and twice"), "#9c63c2",
     tr("Sale al extranjero entre media y dos toneladas por cada tonelada de aceite producida.",
        "Between half a tonne and two tonnes go abroad for each tonne of oil made.")),
    ("vende", tr("Sale fuera el doble o más de lo que produce", "Ships abroad twice or more what it makes"),
     "#dd7b2b",
     tr("Sale al extranjero el doble o más del aceite que producen sus almazaras: aceite hecho en otra provincia que "
        "aquí se envasa o se refina.",
        "Twice or more the oil its mills make goes abroad: oil made in another province that is bottled or refined "
        "here.")),
    ("poco", tr("Poco aceite", "Little oil"), "#74704f",
     tr("Produjo menos de 1.000 toneladas de aceite y sacó al extranjero menos de 1.000.",
        "It made under 1,000 tonnes of oil and shipped under 1,000 abroad.")),
]
NAME = tr("Del olivo a la botella", "From grove to bottle")
UNIT = tr("aceite que sale al extranjero frente al que se produce", "oil shipped abroad against oil made")
NULL_LABEL = tr("Ni almazaras ni exportaciones de aceite", "Neither mills nor olive oil exports")
# The legend shows the note open on a phone, under the categories: one sentence. The rule behind it is in ORIGIN,
# inside the folded description.
NOTE = tr("El aceite envasado o refinado sale en la aduana desde la provincia de la envasadora, no desde la del olivar.",
          "Bottled or refined oil leaves customs from the bottler's province, not from the grove's.")
ORIGIN = tr(
    "La provincia de una exportación es donde el aceite se obtuvo, elaboró o transformó o, si no consta, donde se "
    "comercializó o desde donde salió (nota metodológica de comercio exterior de la Agencia Tributaria; para la UE, "
    "Intrastat, BOE-A-2022-1361, 4.1.2.3). El aceite a granel viaja entre provincias antes de envasarse. Las ventas "
    "dentro de España no están en estas cifras, así que poca exportación no quiere decir que el aceite se quede en la "
    "provincia. ",
    "The province of an export is where the oil was obtained, made or processed or, failing that, where it was sold or "
    "shipped from (the Agencia Tributaria's foreign trade methodology note; for the EU, Intrastat, BOE-A-2022-1361, "
    "4.1.2.3). Bulk oil moves between provinces before bottling. Sales inside Spain are not in these figures, so a low "
    "ratio does not mean the oil stays in the province. ")
CREDIT = tr("Fuentes: SIMO (Ministerio de Agricultura, Pesca y Alimentación), Agencia Tributaria e INE.",
            "Sources: SIMO (Ministry of Agriculture, Fisheries and Food), Agencia Tributaria and INE.")
# The map's tooltip joins a hex's lines with " · ", so a line uses none of its own.
GROVE = tr("{name}: {ha} ha de olivar (censo {year})", "{name}: {ha} ha of olive grove ({year} census)")
GROVE_NONE = tr("{name}: olivar sin dato publicado (censo {year})", "{name}: no published olive grove figure ({year} census)")
MILL = tr("; {mills}{reporting} {made} {oil} t de aceite en la campaña {campaign}; {bottlers}",
          "; {mills}{reporting} {made} {oil} t of oil in the {campaign} campaign; {bottlers}")
MILL_GROUP = tr("; cifras del SIMO para {group}, en un solo grupo: {mills}{reporting} {made} {oil} t de aceite en la "
                "campaña {campaign}; {bottlers}",
                "; SIMO figures for {group}, as one group: {mills}{reporting} {made} {oil} t of oil in the {campaign} "
                "campaign; {bottlers}")
NO_MILL = tr("; ninguna almazara registrada en el SIMO en la campaña {campaign}",
             "; no mill registered in SIMO in the {campaign} campaign")
OUT = tr("; salieron al extranjero {exported} t", "; {exported} t went abroad")
OUT_GROUP = tr("; salieron al extranjero {exported} t desde {name} y {group_exported} t desde todo el grupo",
               "; {exported} t went abroad from {name} and {group_exported} t from the whole group")
RATIO = tr(", {ratio} por cada tonelada producida", ", {ratio} for each tonne made")
RATIO_GROUP = tr(", el grupo {ratio} por cada tonelada producida", ", the group {ratio} for each tonne made")
# A province coloured by its own exports under its group's oil (E426): what that comparison says, in plain words.
OWN_MORE = tr("; {name} sacó fuera al menos el doble de lo que pudo producir, porque todo el grupo hizo {oil} t",
              "; {name} shipped abroad at least twice what it could have made, since the whole group made {oil} t")
OWN_LITTLE = tr("; poco aceite: todo el grupo hizo menos de 1.000 t y desde {name} salieron menos de 1.000",
                "; little oil: the whole group made under 1,000 t and under 1,000 t left {name}")
MILLS_N = (tr("{n} almazara", "{n} mill"), tr("{n} almazaras", "{n} mills"))
MADE_N = (tr("produjo", "made"), tr("produjeron", "made"))  # the verb agrees with the mills
REPORTING_N = tr(" ({n} con datos)", " ({n} with data)")
# SIMO's bottlers sheet counts the firms that report to it («Nº DE EMPRESAS QUE ENVÍAN DATOS»), not every bottler.
BOTTLERS_N = (tr("{n} envasadora con datos", "{n} bottler reporting"), tr("{n} envasadoras con datos", "{n} bottlers reporting"))
UNDER = tr("menos de {x}", "under {x}")  # a positive figure that would print as 0
# How a community reads inside a sentence, where it differs from COMMUNITY_NAMES («the Basque Country»).
IN_SENTENCE = {"04": tr("las Illes Balears", "the Balearic Islands"), "05": tr("Canarias", "the Canary Islands"),
               "10": tr("la Comunitat Valenciana", "the Valencian Community"),
               "13": tr("la Comunidad de Madrid", "the Community of Madrid"),
               "14": tr("la Región de Murcia", "the Region of Murcia"), "16": tr("el País Vasco", "the Basque Country")}


def counted(n: int, forms: tuple[Text, Text]) -> Text:
    """«1 almazara», «3 almazaras»: the noun agrees with the count."""
    return forms[n != 1].format(n=n)


def half_up(x: float, decimals: int = 0) -> float:
    """`x` rounded half up, as the browser's Intl rounds it: the lens's 1.037.360,5 t and the advisor's both print
    1.037.361 (Python's format would round half to even)."""
    return float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP))


def category(oil_t: float | None, exported_t: float | None) -> int | None:
    """E425: the category index of a unit from its tonnes of oil made and shipped abroad (None counts as 0); None when
    it has neither."""
    m, e = oil_t or 0.0, exported_t or 0.0
    if m == 0 and e == 0:
        return None
    if m < LITTLE_T and e < LITTLE_T:
        return 3
    if m == 0:
        return 2
    r = e / m
    return 2 if r >= HIGH else 0 if r < LOW else 1


def bounded_category(ceiling_t: float, exported_t: float) -> int | None:
    """The category of a province whose own oil is unknown but at most `ceiling_t` (its SIMO group's), when every
    value from 0 to the ceiling gives the same one; None when the ceiling cannot decide. Under 1,000 t both, «Poco
    aceite» holds even if it made nothing."""
    if exported_t < LITTLE_T:
        return 3 if ceiling_t < LITTLE_T else None
    return 2 if ceiling_t == 0 or exported_t / ceiling_t >= HIGH else None


def province_category(exported_t: float, unit: dict | None) -> tuple[int | None, str]:
    """(category, basis) of a province: its unit's ("unit"); in a group, from its own exports under the group's oil
    ("bound") or else the group's ("group"); with no unit, from its exports alone ("exports")."""
    if unit is None:
        return category(None, exported_t), "exports"
    if not unit["grouped"]:
        return unit["category"], "unit"
    own = bounded_category(unit["oil_t"], exported_t)
    return (own, "bound") if own is not None else (unit["category"], "group")


def ratio(oil_t: float, exported_t: float) -> float | None:
    """Tonnes shipped abroad per tonne of oil made, four decimals (the texts print two, «menos de 0,01» under that);
    None under LITTLE_T made, where a few tonnes more or less swing it by hundreds (Galicia made 7 t)."""
    return round(exported_t / oil_t, 4) if oil_t >= LITTLE_T else None


def small(x: float, decimals: int) -> Num | Text:
    """`x` with `decimals`, rounded half up; «menos de 0,1» for a positive figure that would print as 0 (Lugo's
    0.003 t abroad, Huesca's 0.003 t per tonne)."""
    shown = half_up(x, decimals)
    return UNDER.format(x=Num(10 ** -decimals, decimals)) if x > 0 and shown == 0 else Num(shown, decimals)


def tons(x: float) -> Num | Text:
    """Tonnes as a tooltip writes them: whole, with one decimal under 10 (Ceuta's 0.2 t is not 0)."""
    return small(x, 1 if 0 < x < 10 else 0)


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


def campaign_window(campaign: str) -> list[str]:
    """«2024/25» → ["2024-10", "2025-09"], the months of an olive oil campaign."""
    first = int(campaign[:4])
    return [f"{first}-10", f"{first + 1}-09"]


def make_doc(simo: dict, aeat: dict, census: dict) -> dict:
    """aceite.json (docs/DATA_CONTRACTS.md) from the three interims."""
    if aeat["window"] != campaign_window(simo["campaign"]):
        raise ValueError(f"{AEAT}: window {aeat['window']} is not SIMO's campaign {simo['campaign']} "
                         f"({campaign_window(simo['campaign'])}): update MONTHS")
    ha = olive_ha(census)
    exports = aeat["provinces"]
    units = []
    for u in simo["units"]:
        provs = u["provinces"]
        has = [ha.get(p) for p in provs]
        exported = round(sum(exports.get(p, {}).get("olive_t", 0.0) for p in provs), 3)
        units.append({
            "name": unit_name(u), "community": u["community"], "provinces": provs, "grouped": bool(u["grouped"]),
            "mills": u["mills"], "mills_reporting": u["mills_reporting"], "oil_t": u["oil_t"],
            "bottlers": u["bottlers"], "olive_ha": None if any(h is None for h in has) else round(sum(has)),
            "exported_t": exported,
            "exported_eur": round(sum(exports.get(p, {}).get("olive_eur", 0.0) for p in provs)),
            "ratio": ratio(u["oil_t"], exported), "category": category(u["oil_t"], exported),
        })
    unit_of = {p: k for k, u in enumerate(units) for p in u["provinces"]}
    provinces = {}
    for code in PROVINCES:
        e = exports.get(code, {})
        exported = round(e.get("olive_t", 0.0), 3)  # kilograms: Lugo's 3 kg are not 0
        k = unit_of.get(code)
        cat, basis = province_category(exported, units[k] if k is not None else None)
        provinces[code] = {"unit": k, "olive_ha": None if ha.get(code) is None else round(ha[code]),
                           "exported_t": exported, "exported_eur": round(e.get("olive_eur", 0.0)),
                           "category": cat, "category_by": basis}
    s, a = simo["spain"], aeat["spain"]
    spain = {"mills": s["mills"], "mills_reporting": s["mills_reporting"], "oil_t": s["oil_t"],
             "bottlers": s["bottlers"], "bottlers_large": s["bottlers_large"], "operators": s["operators"],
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
    reporting = REPORTING_N.format(n=u["mills_reporting"]) if u["mills_reporting"] < u["mills"] else ""
    fields = {"mills": counted(u["mills"], MILLS_N), "reporting": reporting, "made": MADE_N[u["mills"] != 1],
              "oil": tons(u["oil_t"]),
              "campaign": doc["campaign"], "bottlers": counted(u["bottlers"], BOTTLERS_N)}
    ratio_line = RATIO_GROUP if u["grouped"] else RATIO
    line = (grove + MILL_GROUP.format(group=u["name"], **fields) + OUT_GROUP.format(
        exported=tons(p["exported_t"]), name=name, group_exported=tons(u["exported_t"])) if u["grouped"]
        else grove + MILL.format(**fields) + OUT.format(exported=tons(u["exported_t"])))
    line += ratio_line.format(ratio=small(u["ratio"], 2)) if u["ratio"] is not None else ""
    if p["category_by"] != "bound":
        return line
    own = OWN_MORE if p["category"] == 2 else OWN_LITTLE
    return line + own.format(name=name, oil=tons(u["oil_t"]))


def grouped_communities(doc: dict) -> Text:
    """The communities SIMO reports in groups, from the units: «Castilla y León (en parte), Galicia y País Vasco»."""
    items = []
    for u in doc["units"]:
        if u["grouped"]:
            c = IN_SENTENCE.get(u["community"], COMMUNITY_NAMES[u["community"]])
            whole = set(u["provinces"]) == set(COMMUNITIES[u["community"]][1])
            items.append(c if whole else tr("{c} (en parte)", "{c} (in part)").format(c=c))
    return and_list(items)


def export_gap(spain: dict) -> float | None:
    """AEAT's export total against SIMO's, as a share off; None when SIMO gives no total."""
    return spain["exported_t"] / spain["exported_t_simo"] - 1 if spain["exported_t_simo"] else None


GAP = tr("La suma de la Agencia Tributaria ({aeat} t) queda a {gap} del balance del SIMO ({simo} t). ",
         "The Agencia Tributaria's sum ({aeat} t) is {gap} off SIMO's balance ({simo} t). ")


def description(doc: dict) -> Text:
    s = doc["spain"]
    gap = export_gap(s)
    text = tr(
        "Tres pasos de la cadena del aceite de oliva en cada provincia, cada uno de su fuente y su año. El olivar, en "
        "hectáreas del Censo Agrario {year} del INE (dónde están los olivos, en la categoría «Olivar» de la lente "
        "«Cultivos»). Las almazaras y las toneladas de aceite que produjeron en la campaña {campaign} (octubre a "
        "septiembre), del SIMO, el sistema de información de los mercados oleícolas del Ministerio de Agricultura. Y "
        "el aceite de oliva (NC 1509) que salió al extranjero, Unión Europea incluida, en los mismos meses, de los "
        "ficheros de comercio exterior de la Agencia Tributaria por provincia de origen; el orujo (NC 1510) se cuenta "
        "aparte. El color compara las toneladas que salen al extranjero con las que se producen, con cortes en la "
        "mitad y en el doble. Por debajo de 1.000 toneladas producidas y 1.000 exportadas, «{c3}». Los cortes son "
        "convenciones de este mapa. El SIMO da juntas las provincias de {groups}. Una provincia de un grupo no tiene "
        "cifra propia de aceite, pero no pudo hacer más que todo el grupo: si con ese máximo su propia exportación ya "
        "decide el color, lleva ese; si no, el del grupo. ",
        "Three steps of the olive oil chain in each province, each from its own source and year. The grove, in "
        "hectares from INE's {year} Agricultural Census (where the trees are: the “Olive groves” category of the "
        "“Crops” lens). The mills and the tonnes of oil they made in the {campaign} campaign (October to September), "
        "from SIMO, the Ministry of Agriculture's olive oil market information system. And the olive oil (CN 1509) "
        "shipped abroad, EU included, over the same months, from the Agencia Tributaria's foreign trade files by "
        "province of origin; pomace oil (CN 1510) is counted separately. The colour compares the tonnes shipped abroad "
        "with the tonnes made, with cut-offs at half and at twice. Under 1,000 tonnes made and 1,000 shipped, "
        "“{c3}”. The cut-offs are conventions of this map. SIMO reports the provinces of {groups} together. A "
        "province in a group has no oil figure of its own, but it cannot have made more than the whole group: if its "
        "own exports decide the colour with that maximum, it takes that one; if not, the group's. ",
    ).format(year=str(CENSUS_YEAR), campaign=doc["campaign"], groups=grouped_communities(doc),
             c3=CATEGORIES[3][1]) + ORIGIN
    if gap is not None:
        text += GAP.format(aeat=Num(half_up(s["exported_t"]), 0), simo=Num(half_up(s["exported_t_simo"]), 0),
                           gap=share_text(abs(gap), 1))
    return text + CREDIT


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
    by_id = lens_files.lenses_by_id(web)  # with the values, wherever they are stored (A178)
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
        if u["category"] != category(u["oil_t"], u["exported_t"]):
            bad.append(f"unit {k} ({u['provinces']}): category {u['category']}, its figures give "
                       f"{category(u['oil_t'], u['exported_t'])}")
        if u["grouped"]:
            summed = round(sum(provinces[p]["exported_t"] for p in u["provinces"]), 3)
            if abs(summed - u["exported_t"]) > 0.2:
                bad.append(f"group {u['provinces']}: exported {u['exported_t']} t, its provinces {summed} t")
    for k, (code, v) in enumerate(zip(codes, values)):
        p = provinces[code]
        want, basis = province_category(p["exported_t"], units[p["unit"]] if p["unit"] is not None else None)
        if (v != want and (v is not None or k in mapped)) or p["category"] != want or p.get("category_by") != basis:
            bad.append(f"{code}: value {v}, file {p['category']} ({p.get('category_by')}), its figures give {want} "
                       f"({basis})")
        if p["unit"] is not None and code not in units[p["unit"]]["provinces"]:
            bad.append(f"{code}: not in its unit {p['unit']}")
    s = doc["spain"]
    gap = export_gap(s)
    if gap is None or abs(gap) > EXPORT_GAP:
        out.append(("WARN", f"{LENS_ID}: AEAT exports {s['exported_t']:,.0f} t against SIMO's {s['exported_t_simo']:,.0f} "
                            f"t ({gap:+.1%})" if gap is not None else f"{LENS_ID}: SIMO gives no exports"))
    due = definitive_due(doc["exports_definitive_through"])
    if doc["exports_window"][1] > doc["exports_definitive_through"] and (doc.get("exports_updated") or "") > due:
        out.append(("NOTE", f"{LENS_ID}: the AEAT files are of {doc['exports_updated']}, after {due}: the months after "
                            f"{doc['exports_definitive_through']} may be final now; check «Datos definitivos» and move "
                            "DEFINITIVE_THROUGH"))
    if bad:
        return out + [("FAIL", f"{LENS_ID}: {m}") for m in bad[:10]]
    shown = Counter(values)
    return out + [("PASS", f"{LENS_ID}: {len(codes)} provinces, "
                           + ", ".join(f"{ids[k]} {shown[k]}" for k in range(len(ids)))
                           + f", none {shown[None]}; {len(units)} SIMO units; exports AEAT/SIMO "
                           + (f"{gap:+.1%}" if gap is not None else "n/a"))]

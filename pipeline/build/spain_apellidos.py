"""Surnames on Spain's map, from INE's most frequent first surnames by province of residence (sources/es/ine_apellidos.py;
DECISIONS A98, E287-E289).

Four lenses in the group "people", each hex taking its province's figure (INE publishes provinces, nothing smaller):

* `apellido_frecuente`: the province's most frequent first surname, one category per surname that leads a province
  (ordered by the provinces it leads, then by name). Its tooltip line names the province's three most frequent and its
  most characteristic surname; `distinctive` holds that surname for each line of `names` (the daily game reads it).
* `apellido_todos`, «Aquí todos son García»: the share of residents whose first surname is their province's most
  frequent one, its ‰ ÷ 1000. The tooltip line names that surname («Aquí todos son Fernández») with the count INE
  publishes; the name is written with its accents from SPELLING, the only place the map does not keep INE's form
  (DECISIONS E322). Spain's figure is the same measure over Spain: the residents who bear their province's most
  frequent surname, added up, ÷ Spain's residents (`spain_todos`).
* `apellidos_diez`: the share of residents whose first surname is one of the province's ten most frequent, the sum of
  their ‰. Ten is our convention; INE publishes fifty. Spain's figure is the share with one of Spain's ten, and its
  `national_unit` says so.
* `apellido`: the ‰ of residents whose first surname is the one the panel asks for (web/js/ext/apellidos), GARCIA by
  default, Spain's most frequent and one of the nine in the fifty of every province. A province where the surname is
  not among its fifty stays null. The domain is fixed on a log scale, so a colour means the same ‰ for any surname.

The most characteristic surname of a province is the one of its fifty with the highest ratio between its ‰ in the
province and its ‰ in Spain (Spain's: the people with it as first surname ÷ Spain's residents), a location quotient.

apellidos.json holds the provinces' fifty with these measures and Spain's hundred; apellidos_espana.json the national
list of every surname of 20 people or more, which the panel fetches only when its search field is first used. The
builder of the files is `build()`; spain.py calls `lenses()` for lenses.json, and SOURCES go into its REQUIRES.
"""

from __future__ import annotations

import json
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from ..check import cell_values
from ..core.lang import Num, Text, tr
from ..core.store import load_interim_payload, write_web
from ..countries import active
from ..sources.es.provinces import PROVINCES, display_name
from .spain_daily import share_text
from .spain_national import national as national_figure
from .texts_es import vintage as vintage_text

SOURCES = ["ine_apellidos"]
SOURCE = SOURCES[0]
REQUIRES = SOURCES
FILE, SPAIN_FILE = "apellidos", "apellidos_espana"
PRODUCES = [f"{FILE}.json", f"{SPAIN_FILE}.json"]
COUNTRIES = ("es",)

LEADER, TODOS, TEN, YOURS = "apellido_frecuente", "apellido_todos", "apellidos_diez", "apellido"
LENS_IDS = (LEADER, TODOS, TEN, YOURS)
DEFAULT = "GARCIA"  # the surname «Tu apellido» opens with: in the fifty of every province
TOP_N = 10  # the «Diez apellidos» lens: our convention (E288)
TIP_N = 3  # surnames a tooltip line of `apellido_frecuente` names
PER_PROVINCE = 50
# «Tu apellido»: a fixed log domain that holds every ‰ of the provinces' fifty (1.48 to 91.4 on 1 January 2025), so a
# colour means the same for any surname; check() fails when a ‰ falls outside it.
YOURS_DOMAIN = [1.4, 92]
PERMILLE_DIGITS = 2  # ‰ as stored in apellidos.json and the lenses (shown with 1)
RATIO_DIGITS = 3  # the most characteristic surname's ratio as stored; the tooltip and the panel round it once, alike
NATIONAL_MIN_ROWS = 86_000
SUM_TOL = 1e-4  # the provinces' residents must add up to Spain's within 0.01 %
# The categories of `apellido_frecuente` in their order: GARCIA, the surname of most provinces, the quietest (a warm
# grey), then the Okabe-Ito colours (safe for the common colour-vision deficits) and Paul Tol's muted ones after them.
LEADER_QUIET = "#b5ad9c"
LEADER_COLORS = ["#e69f00", "#56b4e9", "#009e73", "#f0e442", "#0072b2", "#d55e00", "#cc79a7", "#44aa99", "#882255",
                 "#999933", "#aa4499"]
TEN_RAMP = ["#2a2238", "#4b3a66", "#6e5a8e", "#9583ad", "#c0b2c9", "#ece3d8"]
TODOS_RAMP = ["#2e2418", "#5a4126", "#86603a", "#b3865a", "#d9b48a", "#f6e6c8"]
# The provinces' most frequent surnames as they are written, for the title of «Aquí todos son …» only (E322): INE writes
# them in capitals without accents, and every other line keeps INE's form. lenses() fails when a province's leader is
# not here, so a new leader in INE's next file stops the build instead of reaching the map in capitals.
SPELLING = {"GARCIA": "García", "FERNANDEZ": "Fernández", "LOPEZ": "López", "RODRIGUEZ": "Rodríguez",
            "SANCHEZ": "Sánchez", "MARTIN": "Martín", "GONZALEZ": "González", "MARTINEZ": "Martínez",
            "MOHAMED": "Mohamed"}
# Most hexes of «Tu apellido» are blank and a surname's ‰ is usually near the low end, so the ramp starts at a blue that
# stands out from the dimmed map, not at a near-black.
YOURS_RAMP = ["#3a4f8f", "#3f7fa6", "#4fa9a6", "#86c98f", "#cfe27d", "#fdf2a6"]

ORIGIN = tr(" Fuente: elaboración propia con datos extraídos del sitio web del INE (www.ine.es), Censo anual de "
            "población a 1 de enero de {year}.",
            " Source: own work with data taken from the INE website (www.ine.es), Annual Population Census on 1 "
            "January {year}.")
NOTE = tr("Solo el primer apellido, de los residentes de cada provincia a 1 de enero de {year}. El INE escribe los "
          "apellidos en mayúsculas y sin tildes, y aquí se dejan así. Son cifras por provincia: el INE no publica nada "
          "más pequeño.",
          "First surname only, of each province's residents on 1 January {year}. INE writes surnames in capitals and "
          "without accents, and they are left so here. These are province figures: INE publishes nothing smaller.")


def interim() -> dict:
    """The interim of SOURCE with its vintage."""
    payload = load_interim_payload(SOURCE)
    return {**payload["data"], "vintage": payload["vintage"]}


def spain_permille(rows: list[list], population: int) -> dict[str, float]:
    """Each surname's ‰ of Spain's residents as first surname, from the national list."""
    return {r[0]: r[1] * 1000 / population for r in rows}


def characteristic(top: list[list], spain: dict[str, float]) -> dict:
    """The surname of a province's ranked list with the highest ratio between its ‰ there and in Spain:
    {name, permille, ratio}. A tie goes to the more frequent in the province (the earlier in the list)."""
    best = max(top, key=lambda r: (r[2] / spain[r[0]], r[1]))
    return {"name": best[0], "permille": best[2], "ratio": round(best[2] / spain[best[0]], RATIO_DIGITS)}


def half_up(x: float, decimals: int, scale: int = 1) -> float:
    """x × scale rounded to `decimals` with halves up, from x's shortest decimal form, as the browser's Intl.NumberFormat
    rounds it (12.5 → 13, 0.0905 as a percentage → 9.1), then ÷ scale. Python's own rounding takes a half to the even
    number (12.5 → 12) and works on the binary value (0.0905 × 100 → 9.0499…), so a figure the panel shows from the same
    stored number would read differently."""
    q = (Decimal(repr(x)) * scale).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP)
    return float(q) / scale


def top_share(top: list[list], n: int = TOP_N) -> float:
    """The share of residents whose first surname is one of the list's first n: the sum of their ‰ ÷ 1000."""
    return round(sum(r[2] for r in top[:n]) / 1000, 4)


def ranked(rows: list[list]) -> list[list]:
    return [[s, c, round(pm, PERMILLE_DIGITS)] for s, c, pm in rows]


def make_doc(data: dict) -> dict:
    """apellidos.json from the interim."""
    spain = spain_permille(data["all"], data["population"])
    provinces = {}
    for code, p in sorted(data["provinces"].items()):
        top = ranked(p["top"])
        c = characteristic(top, spain)
        provinces[code] = {"name": display_name(PROVINCES[code][1]), "population": p["population"], "top": top,
                           "top10_share": top_share(top), "characteristic": c}
    spain_top = ranked(data["spain_top"])
    return {"vintage": vintage_text(data["vintage"]), "source": SOURCE, "date": data["date"],
            "population": data["population"], "spain": {"top10_share": top_share(spain_top), "top": spain_top},
            "provinces": provinces}


def spain_doc(data: dict) -> dict:
    """apellidos_espana.json: every surname of 20 people or more, [name, first, second, both], in INE's order."""
    return {"vintage": vintage_text(data["vintage"]), "source": SOURCE, "population": data["population"],
            "rows": data["all"]}


# --- the lenses --------------------------------------------------------------------------------------------------------

def province_codes(world: dict) -> list[str]:
    """The INE code of each province of world["states"] (codes, or {fips} as world.json writes them)."""
    return [s["fips"] if isinstance(s, dict) else s for s in world["states"]]


def categories(doc: dict) -> list[dict]:
    """One category per surname that leads a province: by the provinces it leads, then by name; the quietest colour to
    the first (GARCIA), which is most of the map."""
    leads = Counter(p["top"][0][0] for p in doc["provinces"].values())
    order = sorted(leads, key=lambda s: (-leads[s], s))
    if len(order) > 1 + len(LEADER_COLORS):
        raise ValueError(f"surnames: {len(order)} province leaders, colours for {1 + len(LEADER_COLORS)}")
    colours = [LEADER_QUIET] + LEADER_COLORS
    return [{"id": s.lower(), "name": s, "color": colours[k],
             "description": tr("El más frecuente en {n} provincias", "The most frequent in {n} provinces").format(
                 n=leads[s]) if leads[s] > 1 else tr("El más frecuente en una provincia",
                                                     "The most frequent in one province")}
            for k, s in enumerate(order)]


def permille(x: float) -> Num:
    return Num(x, 1)


def leader_line(name: str, p: dict) -> Text:
    """A province in the tooltip of `apellido_frecuente`: its three most frequent surnames and its most characteristic.
    «Teruel: GARCIA 18,4 ‰, MARTIN 15,0 ‰, LOPEZ 12,1 ‰ · el más característico, ALQUEZAR (2,6 ‰, 107 veces su peso
    en España)»."""
    top = p["top"][:TIP_N]
    slots = ", ".join(f"{{s{k}}} {{p{k}}} ‰" for k in range(len(top)))
    c = p["characteristic"]
    return tr("{name}: " + slots + " · el más característico, {c} ({cp} ‰, {ratio} veces su peso en España)",
              "{name}: " + slots + " · the most characteristic, {c} ({cp}‰, {ratio} times its share in Spain)").format(
        name=name, c=c["name"], cp=permille(c["permille"]), ratio=Num(half_up(c["ratio"], 0), 0),
        **{f"s{k}": r[0] for k, r in enumerate(top)}, **{f"p{k}": permille(r[2]) for k, r in enumerate(top)})


def ten_description(doc: dict) -> Text:
    """What `apellidos_diez` measures, Spain's figure and the three provinces at each end."""
    by = sorted(doc["provinces"].values(), key=lambda p: (p["top10_share"], p["name"]))
    ends = by[:3] + by[-3:][::-1]
    low, high = (", ".join(f"{{n{k}}} ({{s{k}}})" for k in ks) for ks in (range(3), range(3, 6)))
    return tr(
        "La parte de los residentes cuyo primer apellido es uno de los diez más frecuentes de su provincia: la suma de "
        "sus ‰. Diez es una convención nuestra; el INE publica cincuenta por provincia. En España, los diez más "
        "frecuentes del país suman el {spain}. Donde más se reparten los apellidos: " + low + "; donde menos: " + high
        + ".",
        "The share of residents whose first surname is one of their province's ten most frequent: the sum of their ‰. "
        "Ten is our convention; INE publishes fifty per province. In Spain, the country's ten most frequent add up to "
        "{spain}. Where surnames are most spread out: " + low + "; where least: " + high + ".").format(
        spain=share(doc["spain"]["top10_share"]), **{f"n{k}": p["name"] for k, p in enumerate(ends)},
        **{f"s{k}": share(p["top10_share"]) for k, p in enumerate(ends)})


def leader_share(p: dict) -> float:
    """The share of a province's residents whose first surname is its most frequent: that surname's ‰ ÷ 1000."""
    return round(p["top"][0][2] / 1000, 5)


def spain_todos(doc: dict) -> float:
    """Spain's figure of `apellido_todos`: Σ of each province's most frequent surname's count ÷ the provinces'
    residents, the same measure the hexes show."""
    provs = doc["provinces"].values()
    return round(sum(p["top"][0][1] for p in provs) / sum(p["population"] for p in provs), 5)


def spelled(surname: str) -> str:
    if surname not in SPELLING:
        raise ValueError(f"surnames: {surname} leads a province and has no written form in SPELLING")
    return SPELLING[surname]


def todos_line(p: dict) -> Text:
    """A province in the tooltip of `apellido_todos`: «Aquí todos son Fernández · 71.173 residentes lo llevan de primer
    apellido»."""
    lead = p["top"][0]
    return tr("Aquí todos son {s} · {n} residentes lo llevan de primer apellido",
              "Everyone here is a {s} · {n} residents bear it as their first surname").format(
        s=spelled(lead[0]), n=Num(lead[1], 0))


def todos_description(doc: dict) -> Text:
    """What `apellido_todos` measures, its denominator, Spain's figure and the three provinces at each end."""
    by = sorted(doc["provinces"].values(), key=lambda p: (leader_share(p), p["name"]))
    ends = by[:3] + by[-3:][::-1]
    low, high = (", ".join(f"{{n{k}}} ({{l{k}}}, {{s{k}}})" for k in ks) for ks in (range(3), range(3, 6)))
    spain = doc["spain"]["top"][0]
    return tr(
        "La parte de los residentes de cada provincia cuyo primer apellido es el más frecuente de su provincia: su ‰ "
        "en la tabla del INE ÷ 1.000. Cuenta a todos los residentes a 1 de enero, solo por el primer apellido. El "
        "apellido cambia de una provincia a otra; el recuadro lo nombra. Sumadas las provincias, el {all} de los "
        "residentes de España lleva el más frecuente de la suya: es la cifra de España de la leyenda. El más frecuente "
        "de España, {sp}, lo lleva el {spain}. Donde menos se repite el primero: " + low + "; donde más: " + high + ".",
        "The share of each province's residents whose first surname is their province's most frequent: its ‰ in INE's "
        "table ÷ 1,000. It counts every resident on 1 January, by first surname only. The surname changes from one "
        "province to another; the tooltip names it. Adding up the provinces, {all} of Spain's residents bear their "
        "own province's most frequent: that is Spain's figure in the legend. Spain's most frequent, {sp}, is borne by "
        "{spain}. Where the "
        "first repeats least: " + low + "; where most: " + high + ".").format(
        all=share(spain_todos(doc)), sp=spain[0], spain=share(spain[2] / 1000), **{f"n{k}": p["name"] for k, p in enumerate(ends)},
        **{f"l{k}": p["top"][0][0] for k, p in enumerate(ends)},
        **{f"s{k}": share(leader_share(p)) for k, p in enumerate(ends)})


def share(x: float) -> Text:
    """A share with one decimal, as the panel's pct(x, 1) writes it."""
    return share_text(half_up(x, 1, 100), 1)


def lenses(world: dict, data: dict | None = None) -> list[dict]:
    """The four lenses. `data` is the interim of SOURCE (loaded when omitted)."""
    data = interim() if data is None else data
    doc = make_doc(data)
    codes = province_codes(world)
    provs = [doc["provinces"][c] for c in codes]
    owner = world["owner"]
    year = doc["date"][:4]
    cats = categories(doc)
    index = {c["name"]: k for k, c in enumerate(cats)}
    origin, note = ORIGIN.format(year=year), NOTE.format(year=year)
    per_cell = lambda f: [f(provs[o]) if o >= 0 else None for o in owner]  # spain.py writes them per province
    common = {"group": "people", "icon": "l-surname", "source": SOURCE, "touch_details": True, "higher_is": "neutral",
              "note": note, "values_by": "state"}
    default = next((r[2] for r in provs[0]["top"] if r[0] == DEFAULT), None)
    if any(next((r for r in p["top"] if r[0] == DEFAULT), None) is None for p in provs) or default is None:
        raise ValueError(f"surnames: {DEFAULT} is not in the fifty of every province")
    return [{
        "id": LEADER, "name": tr("Apellido más frecuente", "Most common surname"), "emoji": "🪪", **common,
        "unit": tr("primer apellido más frecuente de la provincia", "the province's most frequent first surname"),
        "format": "category", "scale": "linear", "categories": cats, "ramp": [c["color"] for c in cats],
        "domain": [0, len(cats) - 1], "hide_empty": True,
        "description": tr(
            "El primer apellido que más residentes de la provincia llevan. GARCIA lo es en la mayoría de las "
            "provincias, así que el mapa lo pinta con el color más apagado. El recuadro da los tres más frecuentes y el "
            "más característico: el de sus cincuenta más frecuentes que más pesa en la provincia comparado con su peso "
            "en España (su ‰ en la provincia ÷ su ‰ en España).",
            "The first surname borne by the most residents of the province. GARCIA is so in most provinces, so the map "
            "paints it in the quietest colour. The tooltip gives the three most frequent and the most characteristic: "
            "the one of its fifty most frequent with the most weight in the province compared with its weight in Spain "
            "(its ‰ in the province ÷ its ‰ in Spain).") + origin,
        "values": per_cell(lambda p: index[p["top"][0][0]]),
        "names": [leader_line(p["name"], p) for p in provs],
        "labels_by": "state",
        "distinctive": [p["characteristic"]["name"] for p in provs],
    }, {
        "id": TODOS, "name": tr("Aquí todos son García", "Everyone here is a García"), "emoji": "🪪", **common,
        "heading": tr("Llevan el apellido más común de su provincia", "Residents with their province's most common surname"),
        "unit": tr("de los residentes lleva el primer apellido más frecuente de su provincia",
                   "of residents bear their province's most frequent first surname"),
        "format": "pct", "decimals": 1, "scale": "linear", "ramp": TODOS_RAMP,
        **national_figure(spain_todos(doc), "source", 5),
        "description": todos_description(doc) + origin,
        "values": per_cell(leader_share),
        "names": [todos_line(p) for p in provs],
        "labels_by": "state",
    }, {
        "id": TEN, "name": tr("Diez apellidos", "Ten surnames"), "emoji": "🔟", **common,
        "unit": tr("de los residentes lleva uno de los diez primeros apellidos más frecuentes de su provincia",
                   "of residents bear one of their province's ten most frequent first surnames"),
        "format": "pct", "decimals": 1, "unit_in_value": True, "scale": "linear", "ramp": TEN_RAMP,
        # Spain's figure is the share with one of Spain's ten, not with each province's own ten (E288): the unit says so.
        **national_figure(doc["spain"]["top10_share"], "source", 4),
        "national_unit": tr("de los residentes lleva uno de los diez primeros apellidos más frecuentes de España, no los "
                            "de su provincia",
                            "of residents bear one of Spain's ten most frequent first surnames, not their province's"),
        "description": ten_description(doc) + origin,
        "values": per_cell(lambda p: p["top10_share"]),
    }, {
        "id": YOURS, "name": tr("Tu apellido", "Your surname"), "emoji": "🔎", **common,
        "heading": tr("{s}, primer apellido", "{s}, first surname").format(s=DEFAULT),
        "unit": tr("‰ de los residentes", "‰ of residents"), "format": "float", "decimals": 1, "scale": "log",
        "domain": YOURS_DOMAIN, "ramp": YOURS_RAMP, "surname": DEFAULT,
        **national_figure(spain_permille(data["all"], data["population"])[DEFAULT], "source", PERMILLE_DIGITS),
        "scale_text": tr("Escala logarítmica fija, de 1,4 a 92 ‰, la misma para cualquier apellido",
                         "Fixed log scale, 1.4 to 92‰, the same for any surname"),
        "null_label": tr("Fuera de sus 50 más frecuentes", "Not among its 50 most frequent"),
        "description": tr(
            "Los residentes de cada provincia cuyo primer apellido es el elegido, por cada mil. Escribe el tuyo en el "
            "panel. El INE publica los cincuenta más frecuentes de cada provincia: donde el apellido no está entre "
            "ellos, la provincia queda en blanco y el recuadro da la cifra del quincuagésimo, que es un máximo. Para "
            "el resto, el panel enlaza con la tabla del INE. La escala es fija, de 1,4 a 92 ‰, la misma para cualquier "
            "apellido.",
            "The residents of each province whose first surname is the chosen one, per thousand. Type yours in the "
            "panel. INE publishes the fifty most frequent of each province: where the surname is not among them, the "
            "province stays blank and the tooltip gives the fiftieth's figure, an upper bound. For the rest, the panel "
            "links to INE's table. The scale is fixed, 1.4 to 92‰, the same for any surname.") + origin,
        "values": per_cell(lambda p: next(r[2] for r in p["top"] if r[0] == DEFAULT)),
    }]


def build() -> None:
    data = interim()
    doc = make_doc(data)
    write_web(f"{FILE}.json", doc)
    write_web(f"{SPAIN_FILE}.json", spain_doc(data))
    leads = Counter(p["top"][0][0] for p in doc["provinces"].values())
    print(f"    surnames {doc['date']}: {len(doc['provinces'])} provinces, leaders "
          + ", ".join(f"{s} {n}" for s, n in leads.most_common()) + f"; {len(data['all']):,} national rows")


# --- check -------------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """apellidos.json, apellidos_espana.json and the four lenses: every hex carries its province's figure, the
    categories are the provinces' leaders, `distinctive` goes with `names`, each line of «Aquí todos son …» names its
    province's leader, each province has its fifty in descending order and every ‰ inside the fixed domain of «Tu
    apellido», the provinces add up to Spain, the national figures are Spain's ten and the provinces' leaders over their
    residents, the values are written once per province (`values_by`), and the national
    list is whole. A NOTE without the files (another country's map has none)."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    path, spath = web / f"{FILE}.json", web / f"{SPAIN_FILE}.json"
    if not path.exists() or not spath.exists():
        return [("NOTE", f"surnames: no {FILE}.json or {SPAIN_FILE}.json (run fetch and process ine_apellidos)")]
    doc, spain = json.loads(path.read_text()), json.loads(spath.read_text())
    by_id = {l["id"]: l for l in json.loads((web / "lenses.json").read_text())["lenses"]}
    world = json.loads((web / "world.json").read_text())
    missing = [i for i in LENS_IDS if i not in by_id]
    if missing:
        return [("FAIL", f"surnames: lenses.json lacks {', '.join(missing)}")]
    bad = []
    provs = doc["provinces"]
    codes = province_codes(world)
    if sorted(provs) != sorted(PROVINCES) or sorted(codes) != sorted(PROVINCES):
        return [("FAIL", f"surnames: {len(provs)} provinces in {FILE}.json, {len(codes)} on the map")]
    for code, p in provs.items():
        top = p["top"]
        if len(top) != PER_PROVINCE or any(b[1] > a[1] for a, b in zip(top, top[1:])):
            bad.append(f"province {code}: not {PER_PROVINCE} rows in descending order")
        beyond = [r[0] for r in top if not YOURS_DOMAIN[0] <= r[2] <= YOURS_DOMAIN[1]]
        if beyond:
            bad.append(f"province {code}: ‰ outside {YOURS_DOMAIN} for {beyond[:3]}")
    added = sum(p["population"] for p in provs.values())
    if abs(added - doc["population"]) > SUM_TOL * doc["population"]:
        bad.append(f"the provinces add up to {added:,} residents, Spain {doc['population']:,}")
    owner = world["owner"]
    leader, todos, ten, yours = (by_id[i] for i in LENS_IDS)
    names = [c["name"] for c in leader["categories"]]
    leaders = {p["top"][0][0] for p in provs.values()}
    if set(names) != leaders or len(names) != len(leaders):
        bad.append(f"{LEADER}: categories {names} are not the provinces' leaders {sorted(leaders)}")
    if not len(leader.get("distinctive", [])) == len(leader.get("names", [])) == len(codes):
        bad.append(f"{LEADER}: distinctive and names are not one per province")
    todos_names = todos.get("names", [])
    if len(todos_names) != len(codes):
        bad.append(f"{TODOS}: names are not one per province")
    else:
        # a line is plain text in a built file, {lang: text} where the file has not been split by language
        text = lambda line: line.get("es", "") if isinstance(line, dict) else line  # noqa: E731
        wrong = [c for c, line in zip(codes, todos_names)
                 if provs[c]["top"][0][0] not in SPELLING or SPELLING[provs[c]["top"][0][0]] not in text(line)]
        if wrong:
            bad.append(f"{TODOS}: lines that do not name their province's leader ({wrong[:5]})")
    want = {
        LEADER: lambda p: names.index(p["top"][0][0]) if p["top"][0][0] in names else -1,
        TODOS: leader_share,
        TEN: lambda p: p["top10_share"],
        YOURS: lambda p: next((r[2] for r in p["top"] if r[0] == yours.get("surname")), None),
    }
    for lens in (leader, todos, ten, yours):
        f = want[lens["id"]]
        if lens.get("values_by") != "state":
            bad.append(f"{lens['id']}: values not written once per province (values_by)")
        values = cell_values(lens, owner)
        off = [c for c, o in enumerate(owner) if values[c] != (f(provs[codes[o]]) if o >= 0 else None)]
        if off:
            bad.append(f"{lens['id']}: {len(off)} hexes whose value is not their province's ({off[:5]})")
    spain_ten = round(sum(r[2] for r in doc["spain"]["top"][:TOP_N]) / 1000, 4)
    if ten.get("national") != spain_ten:
        bad.append(f"{TEN}: national {ten.get('national')} is not Spain's ten, {spain_ten}")
    if todos.get("national") != spain_todos(doc):
        bad.append(f"{TODOS}: national {todos.get('national')} is not the provinces' leaders over their residents, "
                   f"{spain_todos(doc)}")
    rows = spain["rows"]
    if len(rows) < NATIONAL_MIN_ROWS or rows[0][0] != DEFAULT:
        bad.append(f"{SPAIN_FILE}.json: {len(rows):,} rows starting with {rows[0][0] if rows else None}")
    if bad:
        return [("FAIL", f"surnames: {m}") for m in bad]
    return [("PASS", f"surnames: {len(provs)} provinces, {len(names)} leading surnames, {len(rows):,} national rows")]

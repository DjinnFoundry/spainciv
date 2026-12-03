"""«Balnearios del Imserso»: the spas with places in the Imserso Thermal Programme for 2027, on Spain's hexes
(DECISIONS E469-E472).

* **Spas** (`group`): annex III of the call (sources/es/imserso_termalismo.py) has a row per lodging with its own
  price, numbered within a spa ('LANJARÓN 1 (Resto hoteles)', 'LANJARÓN 2 (Hoteles 3*)'). Rows of the same province,
  locality and base name are one spa, in the order of their first row; their codes and shuttle must agree.
* **Place** (`resolve`, `compute`): each spa goes at the capital of its municipality (SIANE's `centre`), on the land hex
  there (spain_named.shore_cell). The annex names localities: those that are a municipality's name (any of its '/'
  forms) resolve by place_key; the rest through TOWNS, indexed by locality and never by spa (E470, E472).
* **Lens** (`lenses()`, called by spain.py): the count of spas per hex, in the group "life", as categories 0 to the
  largest count (a swatch per count) with `spots`, so the few hexes with a spa show at the national view
  (web/js/ext/spots). The tooltip lines go to balnearios.json (`places_from`), one per spa, from one template (`line`):
  the two treatment codes of the annex, each with its name, the price of a stay for each lodging in the first season
  the annex schedules it (the lower months, or only April to October), the extra from April to October and the free
  shuttle.
* **balnearios.json** (`build()`): {version, boe, published, names, labels, spas}.

check() recomputes the counts from the file and checks that the spas cover each row of the annex exactly once.
Nothing here ranks, highlights or describes a single spa: the order is the annex's and every line is the same
template (E472).
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, join_texts, tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.imserso_termalismo import HIGH, LOW, ROWS
from ..sources.es.names import title_es
from . import lens_files
from .game_copy import rounded
from .spain_named import named_counts, shore_cell
from .spain_wonders import place_key
from .texts_es import date_text

SOURCE = "imserso_termalismo"
SOURCES = [SOURCE]  # what spain.py needs for the lens
REQUIRES = ["_world", "siane", SOURCE]
FILE = "balnearios"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
LENS_ID = "balnearios"

# Localities of the annex that are not a municipality's name: (province, locality as the annex writes it) → INE code
# of the municipality they belong to (SIANE), and why.
TOWNS = {
    ("11", "Chiclana"): "11015",  # the short name of Chiclana de la Frontera
    ("18", "Graena"): "18054",  # a village of Cortes y Graena
    ("22", "Vilas de Turbón"): "22233",  # a hamlet of Torre la Ribera
    ("44", "Segura de Baños"): "44211",  # the annex drops the article of Segura de los Baños
    ("39", "Alceda"): "39026",  # a village of Corvera de Toranzo
    ("39", "Caldas de Besaya"): "39025",  # a village of Los Corrales de Buelna
    ("24", "Caldas de luna"): "24164",  # Caldas de Luna, a village of Sena de Luna
    ("02", "Reolid - Salobre"): "02070",  # Reolid, a village of Salobre
    ("13", "Sta. Cruz de Múdela"): "13077",  # Santa Cruz de Mudela, abbreviated and with a stray accent
    ("25", "Caldes de Boí"): "25043",  # a village of la Vall de Boí
    ("25", "Rocallaura - Vallbona de les Monges"): "25238",  # Rocallaura, a village of Vallbona de les Monges
    ("43", "Comarruga"): "43163",  # Coma-ruga, a district of El Vendrell
    ("32", "Laias - Cenlle"): "32025",  # Laias, a village of Cenlle
    ("36", "Caldelas de Tui"): "36055",  # a parish of Tui
    ("36", "Illa da Toxa"): "36022",  # the island of A Toxa, in O Grove
}

# Spa names whose capitals the annex writes without the accent its lower-case words carry («ALICUN» beside
# «Villanueva de las Torres»; «CALDAS DE BOI» beside «Caldes de Boí»): the base name as the annex writes it → the name
# with its accent. Only accents; a name not here is title_es of the annex's.
NAMES = {
    "ALICUN DE LAS TORRES": "Alicún de las Torres",
    "EL PARAISO": "El Paraíso",
    "CALDAS DE BOI": "Caldas de Boí",
    "RIO PAMBRE": "Río Pambre",
    "DAVILA": "Dávila",
}

# The six treatments of the annex's legend, by code: the Spanish must be the legend's word in lower case (`check_legend`).
TREATMENTS = {
    1: tr("reumatológico", "rheumatological"), 2: tr("respiratorio", "respiratory"), 3: tr("digestivo", "digestive"),
    4: tr("renal y vías urinarias", "kidney and urinary tract"), 5: tr("dermatológico", "dermatological"),
    6: tr("nervios", "nerves"),
}
# Every lodging label of the annex: its English, or None for a name that stays as the annex writes it. A new label
# fails the build.
LODGING_EN = {
    "Resto hoteles": "other hotels", "Resto establecimientos": "other establishments", "Hoteles 3*": "3-star hotels",
    "Hoteles 2*": "2-star hotels", "Hotel 4*": "4-star hotel",
    **dict.fromkeys(("Gran Hotel", "Hostales Mutual y Soledad", "Hotel Acualange", "Hotel Balneario",
                     "Hotel Balneario Isla De La Toja", "Hotel Eloy", "Hotel España", "Hotel Gustavo A. Bécquer",
                     "Hotel León", "Hotel Resort", "Hotel Termas", "Hotel Varinia Serena", "Hotel Virrey Palafox",
                     "Hoteles Victoria y Balneario")),
}
NAME_RE = re.compile(r"^(.*?)(?:\s+(\d))?(?:\s*\((.+)\))?$")  # 'LANJARÓN 2 (Hoteles 3*)' → base, number, lodging

NAME = tr("Balnearios del Imserso", "Imserso spas")
HEADING = tr("Balnearios con plazas del Programa de Termalismo del Imserso, {year}",
             "Spas with places in the Imserso Thermal Programme, {year}")
UNIT = tr("balnearios del programa", "spas in the programme")
UNIT_ONE = tr("balneario del programa", "spa in the programme")
NOTE = tr("Solo los balnearios con plazas del Imserso en {year}, no todos los de España. Cada uno, en la capital de su "
          "municipio; el hexágono puede llevar el nombre de un municipio vecino.",
          "Only the spas with Imserso places in {year}, not every spa in Spain. Each one sits at its municipality's "
          "capital; the hex may carry the name of a neighbouring municipality.")
# The categories: a count of spas per hex, from none to the largest.
COUNT = (tr("ninguno", "none"), tr("1 balneario", "1 spa"), tr("{n} balnearios", "{n} spas"))
# A warm one-hue «mineral» ramp (OKLCH hue 70°), one colour per count from 0 up: a muted 0 (L 0.48, C 0.025), then
# amber from L 0.68 up, so a hex with one spa stands out from the land without any. Checked with the dataviz validator as
# an ordinal ramp against the dark map's sea (E469): every land hex has a value, so the no-value grey never shows.
RAMP = ["#675b4f", "#c78a3b", "#e5a659", "#f8c384", "#ffe1b9"]
# The map's tooltip joins a hex's lines with " · ", so a line uses none of its own. The codes keep the annex's hyphen
# between them, each with its name beside it, so no connector of ours says whether they are a pair or a range.
LINE = tr("{head}: tratamientos {c1} ({first}) - {c2} ({second}); turno de {days} días {prices}{season}{shuttle}",
          "{head}: treatments {c1} ({first}) - {c2} ({second}); {days}-day stay {prices}{season}{shuttle}")
HEAD = tr("{name}, en {place}", "{name}, in {place}")
# Every lodging scheduled in the lower months: their price and the extra from April; none: the April price alone.
BOTH_SEASONS = tr("; de abril a octubre, {extra} más", "; April to October, {extra} more")
HIGH_ONLY = tr(", solo de abril a octubre", ", April to October only")
SHUTTLE = tr("; con acercamiento gratuito", "; free shuttle")
DESCRIPTION = tr(
    "Los {n} balnearios con plazas del Programa de Termalismo del Imserso para {year}, según el anexo III de la "
    "convocatoria (BOE de {published}). El programa solo admite establecimientos con manantiales de agua "
    "mineromedicinal declarados de utilidad pública (Orden SSI/1688/2015, art. 1.2). Faltan los balnearios sin "
    "contrato con el Imserso, y la convocatoria deja entrar a otros durante 2027. El anexo tiene {rows} filas "
    "porque algunos balnearios ofrecen varios alojamientos con precio propio (los numera 1, 2, 3); aquí cuentan "
    "como uno. Cada balneario va en el hexágono de la capital de su municipio, no en su sitio exacto. El turno de "
    "{days} días con pensión completa cuesta por persona desde {low} €; de abril a octubre, {extra} € más. Los "
    "turnos de {few} de ellos son solo de abril a octubre, y su línea da ese precio. El anexo escribe los tratamientos "
    "con dos códigos unidos por un guion («1-5»); aquí se nombran esos dos, y el anexo no dice si incluye los de en "
    "medio. Pasa el ratón por un hexágono para ver sus balnearios. Fuente: Boletín Oficial del Estado.",
    "The {n} spas with places in the Imserso Thermal Programme for {year}, from annex III of the call (BOE of "
    "{published}). The Imserso is Spain's institute for older people and social services. The programme only takes establishments with springs of mineral-medicinal water declared of "
    "public utility (Orden SSI/1688/2015, art. 1.2). Spas without a contract with the Imserso are missing, and "
    "the call lets others join during 2027. The annex has {rows} rows because some spas offer several lodgings "
    "with their own price (it numbers them 1, 2, 3); here each spa counts once. Each spa sits on the hex of its "
    "municipality's capital, not at its exact site. A {days}-day stay with full board costs each person from "
    "{low} euros; from April to October, {extra} euros more. Stays at {few} of them are only from April to October, "
    "and their lines give that price. The annex writes the treatments as two codes joined by a hyphen (“1-5”); the two "
    "are named here, and the annex does not say whether the ones in between are included. Hover a hex to see its "
    "spas. Source: BOE, Spain's official gazette.")


def euros(x: float) -> Text:
    """An exact price: '322,45 €' / '€322.45'."""
    return tr("{x} €", "€{x}").format(x=Num(x, 2))


def check_legend(legend: dict[str, str]) -> None:
    if {int(k): v.lower() for k, v in legend.items()} != {k: t["es"] for k, t in TREATMENTS.items()}:
        raise ValueError(f"{SOURCE}: the legend {legend} is not TREATMENTS: translate the new wording")


def group(rows: list[dict]) -> list[dict]:
    """The spas of the annex's rows, in the order of their first row: {base, province, locality, codes, codes_text,
    shuttle, rows (indices), lodgings [{label, prices}]}. Fails when a spa's rows disagree on codes or shuttle."""
    spas: dict[tuple, dict] = {}
    for k, r in enumerate(rows):
        m = NAME_RE.match(r["name"])
        base, label = m.group(1), m.group(3)
        if label is not None and label not in LODGING_EN:
            raise ValueError(f"{SOURCE}: lodging {label!r} of {r['name']!r} is not in LODGING_EN")
        key = (r["province"], r["locality"], base)
        spa = spas.setdefault(key, {"base": base, "province": r["province"], "locality": r["locality"],
                                    "codes": r["codes"], "codes_text": r["codes_text"], "shuttle": r["shuttle"],
                                    "rows": [], "lodgings": []})
        if (spa["codes"], spa["shuttle"]) != (r["codes"], r["shuttle"]):
            raise ValueError(f"{SOURCE}: the rows of {base!r} ({r['locality']}) differ in codes or shuttle")
        spa["rows"].append(k)
        spa["lodgings"].append({"label": label, "prices": r["prices"], "scheduled": r["scheduled"]})
    return list(spas.values())


def municipality_index(municipalities: list[dict]) -> dict[tuple[str, str], set[str]]:
    """(province, place_key of any '/' form of the name) → INE codes."""
    out: dict[tuple[str, str], set[str]] = {}
    for m in municipalities:
        for part in m["name"].split("/"):
            out.setdefault((m["state_fips"], place_key(part)), set()).add(m["geoid"])
    return out


def resolve(spa: dict, index: dict, by_code: dict[str, dict]) -> str:
    """The INE code of a spa's municipality: TOWNS, else the one municipality of its province whose name is one of the
    locality's '/' forms."""
    prov, loc = spa["province"], spa["locality"]
    if (prov, loc) in TOWNS:
        code = TOWNS[(prov, loc)]
        if code not in by_code or by_code[code]["state_fips"] != prov:
            raise ValueError(f"{SOURCE}: TOWNS sends {loc!r} to {code}, not a municipality of province {prov}")
        return code
    codes = set().union(*(index.get((prov, place_key(part)), set()) for part in loc.split("/")))
    if len(codes) != 1:
        raise ValueError(f"{SOURCE}: locality {loc!r} (province {prov}) is {len(codes)} municipalities: add it to TOWNS")
    return codes.pop()


def place_text(locality: str, municipality: str) -> str:
    """The locality as the annex writes it, with its municipality after it when the municipality is not one of the
    locality's parts ('Karrantza Harana/Valle de Carranza', 'Laias - Cenlle': no; 'Alceda (Corvera de Toranzo)')."""
    forms = {place_key(p) for p in municipality.split("/")}
    same = any(place_key(p) in forms for p in re.split(r"\s*/\s*|\s+-\s+", locality))
    return locality if same else f"{locality} ({municipality})"


def extra(spa: dict) -> float:
    """What a stay costs more from April to October than in the other months: the same for every lodging."""
    diffs = {round(lg["prices"][HIGH[0]] - lg["prices"][LOW[0]], 2) for lg in spa["lodgings"]}
    if len(diffs) != 1:
        raise ValueError(f"{SOURCE}: the lodgings of {spa['base']!r} differ in their extra from April: {diffs}")
    return diffs.pop()


def low_season(spa: dict) -> bool:
    """Whether the annex schedules stays in the lower months (LOW) for the spa: True when it does for every lodging,
    False when for none (only April to October). Fails when its lodgings differ, or when one has no stay from April
    to October, as the line could not say either with one template."""
    low = {any(lg["scheduled"][k] for k in LOW) for lg in spa["lodgings"]}
    if len(low) != 1 or not all(any(lg["scheduled"][k] for k in HIGH) for lg in spa["lodgings"]):
        raise ValueError(f"{SOURCE}: the lodgings of {spa['base']!r} are scheduled in different seasons")
    return low.pop()


def stay_price(spa: dict, lodging: dict) -> float:
    """The price the line gives for a lodging: the lower months' when the spa has stays then, else April's."""
    return lodging["prices"][LOW[0] if low_season(spa) else HIGH[0]]


def lodging_text(spa: dict, lodging: dict) -> Text:
    out = euros(stay_price(spa, lodging))
    label = lodging["label"]
    if label is None:
        return out
    return out + tr(f" ({label})", f" ({LODGING_EN[label] or label})")


def spa_name(spa: dict) -> str:
    return NAMES.get(spa["base"]) or title_es(spa["base"])


def line(spa: dict, municipality: str, days: int) -> Text:
    """A spa's tooltip line (LINE). It starts with the place alone when the spa takes the locality's name."""
    (c1, c2), name, place = spa["codes"], spa_name(spa), place_text(spa["locality"], municipality)
    head = place if place_key(name) == place_key(spa["locality"]) else HEAD.format(name=name, place=place)
    season = BOTH_SEASONS.format(extra=euros(extra(spa))) if low_season(spa) else HIGH_ONLY
    return LINE.format(head=head, c1=c1, c2=c2, first=TREATMENTS[c1], second=TREATMENTS[c2], days=days,
                       prices=join_texts([lodging_text(spa, lg) for lg in spa["lodgings"]]), season=season,
                       shuttle=SHUTTLE if spa["shuttle"] else "")


def compute(world: dict, proj, grid: HexGrid, municipalities: list[dict], data: dict) -> dict:
    """Spas with their municipality and hex, their lines, and the count lens's values and labels."""
    check_legend(data["treatments"])
    spas = group(data["rows"])
    index, by_code = municipality_index(municipalities), {m["geoid"]: m for m in municipalities}
    owner = world["owner"]
    for spa in spas:
        spa["municipality"] = resolve(spa, index, by_code)
        spa["cell"] = shore_cell(grid, owner, *proj(*by_code[spa["municipality"]]["centre"]))
        if spa["cell"] < 0:
            raise ValueError(f"{SOURCE}: {spa['base']!r} ({spa['locality']}) falls on no land hex")
    lines = [line(s, by_code[s["municipality"]]["name"], data["turn_days"]) for s in spas]
    counted = named_counts(lines, [[s["cell"]] for s in spas], owner)
    return {"spas": spas, "by_code": by_code, **counted}


def categories(values: list) -> list[dict]:
    """One category per count of spas, from none to the largest (3 today), each with its colour of RAMP."""
    top = max(v or 0 for v in values)
    if top >= len(RAMP):
        raise ValueError(f"{SOURCE}: a hex with {top} spas, and RAMP has colours up to {len(RAMP) - 1}")
    name = lambda k: COUNT[min(k, 2)].format(n=k)
    return [{"id": k, "name": name(k), "color": RAMP[k]} for k in range(top + 1)]


def lens(data: dict, computed: dict) -> dict:
    spas, values = computed["spas"], computed["values"]
    low = min(p for s in spas for lg in s["lodgings"] for p, on in zip(lg["prices"], lg["scheduled"]) if on)
    extras = {extra(s) for s in spas}
    if len(extras) != 1:
        raise ValueError(f"{SOURCE}: spas differ in their extra from April ({extras}): the description says one")
    (more,) = extras
    figure = lambda x: tr(rounded(x, "es"), rounded(x, "en"))  # A128, A129: a price in prose is rounded
    year, published = str(data["year"]), date_text(date.fromisoformat(data["published"]))
    description = DESCRIPTION.format(n=len(spas), rows=len(data["rows"]), days=data["turn_days"], low=figure(low),
                                     extra=figure(more), few=sum(not low_season(s) for s in spas), year=year,
                                     published=published)
    cats = categories(values)
    return {
        "id": LENS_ID, "group": "life", "name": NAME, "heading": HEADING.format(year=year), "icon": "l-balneario",
        "emoji": "♨️", "unit": UNIT, "unit_one": UNIT_ONE, "format": "category", "scale": "linear",
        "domain": [0, len(cats) - 1], "ramp": [c["color"] for c in cats], "categories": cats, "spots": True,
        "higher_is": "neutral", "source": SOURCE, "also_sources": ["siane"], "touch_details": True,
        "note": NOTE.format(year=year), "description": description, "values": values, "places_from": FILE,
    }


def lenses(world: dict, proj, grid: HexGrid, municipalities: list[dict]) -> list[dict]:
    """[the Imserso spas lens]."""
    data = load_interim(SOURCE)
    computed = compute(world, proj, grid, municipalities, data)
    held = sum(1 for v in computed["values"] if v)
    print(f"    imserso spas: {len(data['rows'])} rows → {len(computed['spas'])} spas in {held} hexes")
    return [lens(data, computed)]


def doc(data: dict, computed: dict) -> dict:
    """balnearios.json (docs/DATA_CONTRACTS.md)."""
    by_code = computed["by_code"]
    return {
        "version": 1, "boe": data["boe"], "published": data["published"],
        "names": computed["names"], "labels": [ls or None for ls in computed["labels"]],  # null: no spa (A136)
        "spas": [{"name": spa_name(s), "locality": s["locality"], "municipality": by_code[s["municipality"]]["name"],
                  "lodgings": [lg["label"] for lg in s["lodgings"] if lg["label"] is not None], "cell": s["cell"],
                  "rows": s["rows"]} for s in computed["spas"]],
    }


def build() -> None:
    world = load_interim("_world")
    data = load_interim(SOURCE)
    computed = compute(world, active().world_projection(world), HexGrid(**world["grid"]),
                       load_interim("siane")["municipalities"], data)
    write_web(f"{FILE}.json", doc(data, computed))
    print(f"    {FILE}.json: {len(computed['spas'])} spas")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """The lens and balnearios.json agree, and the spas cover the annex. Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    web = Path(web_dir)
    by_id = lens_files.lenses_by_id(web)
    if LENS_ID not in by_id:
        return [("FAIL", f"{LENS_ID}: lens missing from lenses.json")]
    path = web / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_balnearios)")]
    owner = json.loads((web / "world.json").read_text())["owner"]
    return check_doc(by_id[LENS_ID], json.loads(path.read_text()), owner, ROWS)


def check_doc(lens: dict, doc: dict, owner: list[int], rows: int) -> list[tuple[str, str]]:
    values, labels, names, spas = lens["values"], doc["labels"], doc["names"], doc["spas"]
    if not len(values) == len(labels) == len(owner):
        return [("FAIL", f"{LENS_ID}: {len(values)} values and {len(labels)} labels for {len(owner)} hexes")]
    bad = []
    if off := [c for c, (v, ls) in enumerate(zip(values, labels)) if v != (None if owner[c] < 0 else len(ls or []))]:
        bad.append(f"{len(off)} hexes whose value is not their number of spas ({off[:5]})")
    if wet := [c for c, ls in enumerate(labels) if ls is not None and (owner[c] < 0 or not ls)]:
        bad.append(f"{len(wet)} hexes with labels off land or an empty list ({wet[:5]})")
    total = sum(v or 0 for v in values)
    if not total == len(names) == len(spas):
        bad.append(f"{total} spas counted, {len(names)} lines, {len(spas)} spas in the file")
    if misplaced := [s["name"] for k, s in enumerate(spas) if k not in (labels[s["cell"]] or [])]:
        bad.append(f"spas not listed on their hex: {misplaced[:5]}")
    covered = sorted(r for s in spas for r in s["rows"])
    if covered != list(range(rows)):
        bad.append(f"the spas cover {len(covered)} rows, not each of the annex's {rows} once")
    if bad:
        return [("FAIL", f"{LENS_ID}: {m}") for m in bad]
    hexes = sum(1 for v in values if v)
    return [("PASS", f"{LENS_ID}: {rows} rows → {len(spas)} spas in {hexes} hexes")]

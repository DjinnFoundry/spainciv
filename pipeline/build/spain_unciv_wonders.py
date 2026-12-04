"""Spanish monuments as World Wonders a city can build in the Unciv mod, and the files that make them (Buildings.json,
the home communities' uniques and their Spanish). spain_unciv.py measures them (buildable) into unciv.json's summary;
pipeline/play.py writes the files from that summary. No build(): it is a helper of spain_unciv, not a builder; its
check() reads the summary back (pipeline check).

What is data and what is convention (DECISIONS E259, E260):
* Data (Wikidata, CC0, wikidata_maravillas): each monument's names in Spanish and English (a label or another name of
  the item in that language: the build fails if Wikidata no longer lists it), its date of inception (P571, best rank,
  earliest) and its point (P625), which gives its municipality (SIANE) and so its community.
* Conventions: the era comes from the date (ERA_FROM; a date given as a century must fall in one era as a whole); the
  cost, the technology and the effects are those of a Civ V wonder of that era and of the same kind (MODELS, an
  editorial pick); the community where the monument stands builds it HOME_BONUS_PCT % faster (Egypt's bonus on every
  wonder in Gods & Kings). The Alhambra is already Unciv's own wonder, under that name: it keeps its Unciv entry and
  only gets Andalucía's bonus. The AVE is left out: a 470 km railway is not a building of one city.

Unciv 5.0.1 (android/assets/jsons/Civ V - Gods & Kings/Buildings.json and Techs.json; core/src/com/unciv): a mod's
building with a base building's name would replace it (Ruleset.add: buildings.putAll), so none of ours takes one
(BASE_WONDERS); a building without "cost" takes its technology column's wonderCost (Ruleset.updateBuildingCosts); a
building's name is a buildingFilter (Building.matchesSingleFilter), so the home unique names its wonder; its image is
BuildingIcons/<name> (Portrait.kt), drawn black on Unciv's construction circle, so only its shape (alpha) shows.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from ..core.geo import Shape
from ..core.lang import Text, pick, tr
from ..core.raster import circle
from ..sources.es.provinces import COMMUNITY_OF

# Unciv 5.0.1's base World Wonders (Civ V - Gods & Kings/Buildings.json, every entry with "isWonder"): a mod building
# must not take one of these names.
BASE_WONDERS = frozenset({
    "Temple of Artemis", "Stonehenge", "The Great Library", "The Pyramids", "Mausoleum of Halicarnassus",
    "Statue of Zeus", "The Great Lighthouse", "Hanging Gardens", "Terracotta Army", "The Oracle", "Petra", "Great Wall",
    "Colossus", "Hagia Sophia", "Great Mosque of Djenne", "Chichen Itza", "Machu Picchu", "Angkor Wat", "Alhambra",
    "Notre Dame", "Sistine Chapel", "Forbidden Palace", "Leaning Tower of Pisa", "Himeji Castle", "Taj Mahal",
    "Porcelain Tower", "Kremlin", "The Louvre", "Big Ben", "Brandenburg Gate", "Eiffel Tower", "Statue of Liberty",
    "Neuschwanstein", "Cristo Redentor", "Pentagon", "Sydney Opera House", "Great Firewall", "CN Tower",
    "Hubble Space Telescope", "United Nations"})

RELIGION_ONLY = "Only available <when religion is enabled>"  # a model's unique: not built in a game without religion

# The era of a date (a convention): the first year of each of Unciv's eras.
ERA_FROM = ((-10000, "Ancient era"), (-500, "Classical era"), (500, "Medieval era"), (1450, "Renaissance era"),
            (1750, "Industrial era"), (1870, "Modern era"), (1945, "Atomic era"), (2000, "Information era"))
ERA_NAMES = {  # Unciv's eras in Spanish (android/assets/jsons/translations/Spanish.properties)
    "Ancient era": "Edad Antigua", "Classical era": "Edad Clásica", "Medieval era": "Edad Media",
    "Renaissance era": "Edad del Renacimiento", "Industrial era": "Edad Industrial", "Modern era": "Edad Moderna",
    "Atomic era": "Edad Atómica", "Information era": "Edad Informática"}

# The model wonders: each one's Buildings.json fields as Unciv 5.0.1 has them (Civ V - Gods & Kings), but for "name"
# and "quote", with its era (its technology's column in Techs.json), its cost at Standard speed (the explicit "cost", or
# the column's wonderCost) and its name in Unciv's Spanish.
MODELS = {
    "The Great Lighthouse": {"es": "El Gran Faro", "era": "Classical era", "cost_standard": 185, "fields": {
        "cost": 185, "culture": 1, "greatPersonPoints": {"Great Merchant": 1}, "isWonder": True,
        "uniques": ["Must be next to [Coast]", "[+1] Movement <for [{Military} {Water}] units>",
                    "[+1] Sight <for [{Military} {Water}] units>", "Gain a free [Lighthouse] [in this city]"],
        "requiredTech": "Optics"}},
    "Hanging Gardens": {"es": "Jardines Colgantes", "era": "Classical era", "cost_standard": 250, "fields": {
        "greatPersonPoints": {"Great Artist": 1}, "food": 6, "culture": 1, "isWonder": True,
        "requiredTech": "Mathematics", "uniques": ["Gain a free [Garden] [in this city]"]}},
    "Great Mosque of Djenne": {"es": "Gran Mezquita de Djenné", "era": "Medieval era", "cost_standard": 300, "fields": {
        "culture": 1, "faith": 3, "greatPersonPoints": {"Great Engineer": 1}, "isWonder": True,
        "uniques": ["Gain a free [Mosque] [in this city]", RELIGION_ONLY,
                    "All newly-trained [Missionary] units [in this city] receive the [Devout] promotion",
                    "All newly-trained [Great Prophet] units [in this city] receive the [Devout] promotion"],
        "requiredTech": "Theology"}},
    "Notre Dame": {"es": "Notre Dame", "era": "Medieval era", "cost_standard": 400, "fields": {
        "faith": 4, "happiness": 10, "greatPersonPoints": {"Great Merchant": 1}, "isWonder": True,
        "requiredTech": "Physics"}},
    "Forbidden Palace": {"es": "Palacio Prohibido", "era": "Renaissance era", "cost_standard": 500, "fields": {
        "culture": 1, "isWonder": True, "greatPersonPoints": {"Great Artist": 1},
        "uniques": ["[-10]% Unhappiness from [Population] [in all non-occupied cities]"], "requiredTech": "Banking"}},
    "Cristo Redentor": {"es": "Cristo Redentor", "era": "Modern era", "cost_standard": 1250, "fields": {
        "culture": 5, "isWonder": True, "greatPersonPoints": {"Great Artist": 2},
        "uniques": ["[-10]% Culture cost of adopting new Policies"], "requiredTech": "Plastics"}},
    "Sydney Opera House": {"es": "Ópera de Sídney", "era": "Atomic era", "cost_standard": 1250, "fields": {
        "isWonder": True, "greatPersonPoints": {"Great Artist": 2}, "percentStatBonus": {"culture": 50},
        "uniques": ["Free Social Policy", "Must be next to [Coast]"], "requiredTech": "Ecology"}},
    "Alhambra": {"es": "Alhambra", "era": "Medieval era", "cost_standard": 400, "fields": None},  # Unciv's own
}

# Each model as a sentence names it, with its article in each language, and those whose name is a plural subject.
MODEL_THE = {
    "The Great Lighthouse": tr("el Gran Faro", "the Great Lighthouse"),
    "Hanging Gardens": tr("los Jardines Colgantes", "the Hanging Gardens"),
    "Great Mosque of Djenne": tr("la Gran Mezquita de Djenné", "the Great Mosque of Djenne"),
    "Notre Dame": tr("Notre Dame", "Notre Dame"),
    "Forbidden Palace": tr("el Palacio Prohibido", "the Forbidden Palace"),
    "Cristo Redentor": tr("el Cristo Redentor", "Cristo Redentor"),
    "Sydney Opera House": tr("la Ópera de Sídney", "the Sydney Opera House"),
}
PLURAL_MODELS = {"Hanging Gardens"}

# QID → (English name, the Buildings.json key; Spanish name; model; (the model's free building, ours) or None). Each
# name is a label or another name of the item in Wikidata in its language.
WONDERS = {
    "Q245151": ("Tower of Hercules", "Torre de Hércules", "The Great Lighthouse", None),
    "Q244947": ("Aqueduct of Segovia", "Acueducto de Segovia", "Hanging Gardens", ("Garden", "Aqueduct")),
    "Q33200": ("Mosque-Cathedral of Cordoba", "Mezquita-catedral de Córdoba", "Great Mosque of Djenne", None),
    "Q205136": ("Cathedral of Santiago de Compostela", "Catedral de Santiago de Compostela", "Notre Dame", None),
    "Q28471": ("Monastery of El Escorial", "Monasterio de El Escorial", "Forbidden Palace", None),
    "Q48435": ("Sagrada Família", "Basílica de la Sagrada Familia", "Cristo Redentor", None),
    "Q179199": ("Guggenheim Museum Bilbao", "Museo Guggenheim Bilbao", "Sydney Opera House", None),
    "Q47476": ("Alhambra", "Alhambra", "Alhambra", None),
}
ALHAMBRA = "Q47476"  # Unciv's own wonder: only the home bonus
# The line Unciv shows in italics when a wonder is built (Building.quote, AlertPopup.addWonderBuilt), our own game
# writing (DECISIONS E364): what the monument is like, without an attributed quotation and with one rounded number at
# most. Unciv's own Alhambra keeps its own.
QUOTES = {
    "Q245151": tr("Los romanos la levantaron para guiar a los barcos del Atlántico, y todavía alumbra cada noche.",
                  "The Romans raised it to guide ships on the Atlantic, and it still shines every night."),
    "Q244947": tr("Bloques de granito sin argamasa, en pie desde hace casi dos mil años.",
                  "Granite blocks with no mortar, standing for almost two thousand years."),
    "Q33200": tr("Un bosque de columnas bajo arcos de dovelas rojas y blancas.",
                 "A forest of columns under arches of red and white voussoirs."),
    "Q205136": tr("Al final del Camino, el botafumeiro vuela de lado a lado del crucero sobre los peregrinos.",
                  "At the end of the Way, the botafumeiro swings across the transept above the pilgrims."),
    "Q28471": tr("Palacio, monasterio, basílica y panteón de reyes en un solo edificio de granito.",
                 "Palace, monastery, basilica and royal pantheon in a single granite building."),
    "Q48435": tr("Gaudí pasó en ella sus últimos años, y las obras siguieron sin él.",
                 "Gaudí spent his last years on it, and the work went on without him."),
    "Q179199": tr("Placas de titanio que cambian de color con el cielo de Bilbao, junto a la ría.",
                  "Titanium panels that change colour with the Bilbao sky, beside the estuary."),
}
FREE_BUILDINGS = {"Garden": tr("un Jardín", "a Garden"), "Aqueduct": tr("un Acueducto", "an Aqueduct")}  # Unciv's Spanish

HOME_BONUS_PCT = 20  # Egypt's bonus on every wonder in Gods & Kings ("[+20]% Production when constructing [All] …")
HOME_UNIQUE = "[+{pct}]% Production when constructing [{name}] wonders [in all cities]"  # UniqueType.PercentProductionWonders
WIKIDATA = "https://www.wikidata.org/wiki/{qid}"
CENTURY, YEAR, DAY = 7, 9, 11  # Wikidata's time precisions


def era_of(year: int) -> str:
    """The Unciv era a year falls in (ERA_FROM)."""
    if year < ERA_FROM[0][0]:
        raise ValueError(f"{year}: before the first era")
    return [era for start, era in ERA_FROM if year >= start][-1]


def years_of(inception: dict) -> tuple[int, int]:
    """The first and last year a Wikidata date covers: a century (stored as a year within it, 100 → the 1st century,
    years 1 to 100) or a single year (a day counts as its year)."""
    year, precision = inception["year"], inception["precision"]
    if precision == CENTURY:
        c = century(year)
        return (c - 1) * 100 + 1, c * 100
    if precision in (YEAR, DAY):
        return year, year
    raise ValueError(f"unsupported Wikidata precision {precision}")


def century(year: int) -> int:
    if year < 1:
        raise ValueError(f"{year}: only centuries of the common era")
    return (year + 99) // 100


def date_era(inception: dict) -> str:
    """The era of a Wikidata date: one era for the whole span it covers, or it fails."""
    first, last = years_of(inception)
    if era_of(first) != era_of(last):
        raise ValueError(f"{inception}: spans {era_of(first)} and {era_of(last)}")
    return era_of(first)


def roman(n: int) -> str:
    out = ""
    for value, digits in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
                          (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + digits, n - value
    return out


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def century_text(year: int) -> Text:
    """The century of a year as each language writes it: «siglo XIV» / "14th century"."""
    c = century(year)
    return tr(f"siglo {roman(c)}", f"{ordinal(c)} century")


def date_text(inception: dict) -> Text:
    """A Wikidata date as each language writes it: a century ("siglo II" / "2nd century") or a year ("1882")."""
    years_of(inception)  # a precision we write
    if inception["precision"] == CENTURY:
        return century_text(inception["year"])
    return tr(str(inception["year"]), str(inception["year"]))


def name_checked(item: dict, qid: str, lang: str, name: str) -> str:
    """`name` if Wikidata gives it to the item in `lang` (as its label or another name); the build fails if not."""
    if name != item["labels"].get(lang) and name not in item["aliases"][lang]:
        raise RuntimeError(f"{qid}: Wikidata no longer names it {name!r} in {lang}")
    return name


def municipality_at(shapes: list[tuple[Shape, dict]], lon: float, lat: float) -> dict:
    """The SIANE municipality that holds lon/lat (exactly one, or it fails)."""
    found = [m for s, m in shapes if s.contains(lon, lat)]
    if len(found) != 1:
        raise RuntimeError(f"{lon}, {lat}: in {len(found)} municipalities")
    return found[0]


def buildable(data: dict, municipalities: list[dict], nations: dict[str, tuple]) -> list[dict]:
    """unciv.json's summary.buildable_wonders (a text the same in both languages comes back from unciv.json as a plain
    string: read them with pick) from wikidata_maravillas (load_interim), SIANE's municipalities (geoid,
    name, rings in lon/lat) and spain_unciv.COMMUNITY_NATIONS (community code → (nation name, …))."""
    shapes = [(Shape(m["rings"]), m) for m in municipalities]
    out = []
    for qid, (en, es, model, swap) in WONDERS.items():
        item = data["items"][qid]
        muni, *others = (municipality_at(shapes, *c) for c in item["coords"])  # the first point, the least lon/lat
        if any(m["geoid"] != muni["geoid"] for m in others):
            raise RuntimeError(f"{qid}: its points fall in different municipalities")
        community = COMMUNITY_OF[muni["geoid"][:2]]
        m = MODELS[model]
        era = date_era(item["inception"])
        if era != m["era"]:
            raise RuntimeError(f"{qid}: from {era}, its model {model} from {m['era']}")
        entry = {
            "qid": qid, "name": tr(name_checked(item, qid, "es", es), name_checked(item, qid, "en", en)),
            "base": qid == ALHAMBRA, "municipality": muni["name"], "community": community,
            "nation": nations[community][0], "inception": item["inception"], "date": date_text(item["inception"]),
            "model": tr(m["es"], model), "era": tr(ERA_NAMES[era], era), "cost_standard": m["cost_standard"],
        }
        entry["texts"] = texts(entry, swap)
        out.append(entry)
    return out


def of_the(phrase: Text) -> Text:
    """"de" + a Spanish phrase with its article ("del Gran Faro"); the English as it is ("the Great Lighthouse")."""
    return phrase.map(lambda s, lang: re.sub(r"^de el ", "del ", f"de {s}") if lang == "es" else s)


def texts(entry: dict, swap: tuple[str, str] | None) -> dict[str, list[Text]]:
    """The quote (QUOTES) and the Civilopedia lines of a buildable wonder, in each language (none for Unciv's own):
    where it stands (with its
    nation's name, the civilization the player picks) and its date; that era, technology, cost and effects are a
    convention copied from its model; its home bonus; that it needs religion, when its model does; and its free
    building when it is not its model's."""
    if entry["base"]:
        return {"pedia": []}
    name = pick(entry["model"], "en")
    model, the = MODELS[name], MODEL_THE[name]
    fields = {"where": entry["municipality"], "date": entry["date"], "of_model": of_the(the), "the_model": the,
              "nation": entry["nation"], "pct": HOME_BONUS_PCT}
    lines = [tr("Está en {where}, en {nation}. Fecha en Wikidata: {date}.",
                "It stands in {where}, in {nation}. Date in Wikidata: {date}."),
             tr("Era, tecnología, coste y efectos son una convención del juego: los {of_model}, una maravilla de "
                "Civilization V de la misma era.",
                "Era, technology, cost and effects are a game convention: those of {the_model}, a Civilization V "
                "wonder of the same era."),
             tr("{nation} la construye un {pct} % más rápido: está en su tierra.",
                "{nation} builds it {pct}% faster: it stands on its land.")]
    if RELIGION_ONLY in model["fields"].get("uniques", ()):
        lines.append(tr("Como su modelo, solo se puede construir en una partida con religión.",
                        "Like its model, it can only be built in a game with religion."))
    if swap:
        fields |= {"ours": FREE_BUILDINGS[swap[1]], "theirs": FREE_BUILDINGS[swap[0]],
                   "gives": tr("dan", "give") if name in PLURAL_MODELS else tr("da", "gives")}
        lines.append(tr("Da {ours} gratis; su modelo, {the_model}, {gives} {theirs}.",
                        "It gives {ours} for free; its model, {the_model}, {gives} {theirs}."))
    return {"pedia": [line.format(**fields) for line in lines], "quote": QUOTES[entry["qid"]]}


def buildings_json(entries: list[dict]) -> list[dict]:
    """jsons/Buildings.json: each wonder that is not Unciv's own, its model's fields (a free building swapped where its
    texts say so) and its Civilopedia lines, the first linking to its Wikidata item and the second to its model."""
    out = []
    for e in entries:
        if e["base"]:
            continue
        en, _, model, swap = WONDERS[e["qid"]]
        fields = dict(MODELS[model]["fields"])
        if swap:
            old, new = (f"Gain a free [{b}] [in this city]" for b in swap)
            if old not in fields["uniques"]:
                raise ValueError(f"{model} gives no free {swap[0]}")
            fields["uniques"] = [new if u == old else u for u in fields["uniques"]]
        links = [WIKIDATA.format(qid=e["qid"]), f"Wonder/{model}"]
        pedia = [{"text": pick(line, "en"), **({"link": links[k]} if k < len(links) else {})}
                 for k, line in enumerate(e["texts"]["pedia"])]
        out.append({"name": en, **fields, "quote": pick(e["texts"]["quote"], "en"), "civilopediaText": pedia})
    return out


def home_uniques(entries: list[dict], nation_name: str) -> tuple[str, ...]:
    """The uniques of a nation for the wonders that stand on its land: each built HOME_BONUS_PCT % faster."""
    return tuple(HOME_UNIQUE.format(pct=HOME_BONUS_PCT, name=pick(e["name"], "en")) for e in entries
                 if e["nation"] == nation_name)


def translations(entries: list[dict], lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the wonders' names, quotes and Civilopedia lines (Unciv's own wonder keeps Unciv's)."""
    return [(pick(text, "en"), pick(text, lang)) for e in entries if not e["base"]
            for text in (e["name"], e["texts"]["quote"], *e["texts"]["pedia"])]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's buildable wonders: none takes a base wonder's name and each is of its model's era (by its date in
    Wikidata). PASS with their count, eras and home nations. Nothing without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    entries = json.loads(path.read_text())["summary"].get("buildable_wonders")
    if not entries:
        return [("FAIL", "unciv.json: no summary.buildable_wonders")]
    fails = []
    for w in entries:
        en, _, model, _ = WONDERS[w["qid"]]
        if not w["base"] and en in BASE_WONDERS:
            fails.append(f"{en} would replace Unciv's own wonder of that name")
        era = date_era(w["inception"])
        if era != MODELS[model]["era"]:
            fails.append(f"{en}: from the {era}, its model {model} from the {MODELS[model]['era']}")
    if fails:
        return [("FAIL", f"unciv.json buildable wonders: {'; '.join(fails)}")]
    new = [w for w in entries if not w["base"]]
    eras = ", ".join(f"{n} {era}" for era, n in Counter(MODELS[WONDERS[w["qid"]][2]]["era"] for w in new).items())
    homes = ", ".join(f"{nation} {n}" for nation, n in Counter(w["nation"] for w in entries).items())
    return [("PASS", f"unciv.json buildable wonders: {len(new)} new and {len(entries) - len(new)} of Unciv's own; "
                     f"eras {eras}; home nations {homes}")]


# --- icons ------------------------------------------------------------------------------------------------------------------
# Silhouettes in a 100 px square (y down), as (shapes, holes): Unciv draws a building's image black on its construction
# circle, so only the outline and the openings show.


def box(x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def arch(x0: float, x1: float, spring: float, bottom: float, n: int = 12) -> list[tuple[float, float]]:
    """A round arch from x0 to x1 springing at `spring` (y), down to `bottom`."""
    r, cx = (x1 - x0) / 2, (x0 + x1) / 2
    top = [(cx - r * math.cos(math.pi * k / n), spring - r * math.sin(math.pi * k / n)) for k in range(n + 1)]
    return [(x0, bottom), *top, (x1, bottom)]


def horseshoe(cx: float, cy: float, r: float, half: float, bottom: float, n: int = 20) -> list[tuple[float, float]]:
    """A horseshoe arch: a circle of radius r around (cx, cy) wider than its opening of half-width `half`."""
    a0 = math.asin(half / r)  # where the circle meets the jambs, below its centre
    pts = [(cx + r * math.sin(a), cy + r * math.cos(a)) for a in
           (a0 + (2 * math.pi - 2 * a0) * k / n for k in range(n + 1))]
    return [(cx + half, bottom), *pts, (cx - half, bottom)]


def spire(cx: float, top: float, half: float, bottom: float) -> list[tuple[float, float]]:
    """A tapering spire with a rounded tip."""
    tip = [(cx + 3 * math.cos(math.pi * k / 6), top + 3 - 3 * math.sin(math.pi * k / 6)) for k in range(7)]
    return [(cx - half, bottom), (cx - 3, top + 3), *tip[::-1], (cx + 3, top + 3), (cx + half, bottom)]


def shell(cx: float, cy: float, rx: float, ry: float, angle: float, n: int = 24) -> list[tuple[float, float]]:
    """An ellipse turned by `angle` degrees: a curved titanium shell."""
    a, out = math.radians(angle), []
    for k in range(n):
        t = 2 * math.pi * k / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append((cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a)))
    return out


def _icons() -> dict[str, tuple[list, list]]:
    lighthouse = ([box(24, 86, 76, 94), [(34, 86), (37, 30), (63, 30), (66, 86)], box(40, 18, 60, 30),
                   [(38, 18), (50, 6), (62, 18)]],
                  [box(46, 40, 54, 50), box(46, 60, 54, 70), box(44, 21, 56, 28)])
    lower = [arch(12 + 20 * k, 26 + 20 * k, 62, 95) for k in range(4)]
    upper = [arch(10 + 11 * k, 17 + 11 * k, 34, 46) for k in range(8)]
    aqueduct = ([box(4, 18, 96, 94)], [*lower, *upper])
    mosque = ([box(6, 22, 94, 92), *(box(10 + 14 * k, 14, 18 + 14 * k, 22) for k in range(6))],
              [horseshoe(24 + 26 * k, 50, 11, 8, 92) for k in range(3)])
    santiago = ([box(12, 36, 32, 94), box(68, 36, 88, 94), box(15, 24, 29, 36), box(71, 24, 85, 36),
                 [(15, 24), (22, 8), (29, 24)], [(71, 24), (78, 8), (85, 24)], box(32, 54, 68, 94),
                 [(32, 54), (50, 34), (68, 54)]],
                [arch(43, 57, 76, 94), box(19, 44, 25, 56), box(75, 44, 81, 56), circle(50, 52, 4, 12)])
    escorial = ([box(10, 50, 90, 92), box(4, 34, 18, 92), box(82, 34, 96, 92), [(4, 34), (11, 14), (18, 34)],
                 [(82, 34), (89, 14), (96, 34)], box(38, 36, 62, 50), circle(50, 36, 12, 24), box(48, 14, 52, 26)],
                [*(box(24 + 10 * k, 58, 28 + 10 * k, 66) for k in range(6)),
                 *(box(24 + 10 * k, 74, 28 + 10 * k, 82) for k in range(6)), arch(45, 55, 84, 92)])
    sagrada = ([box(14, 72, 86, 94), spire(24, 26, 7, 74), spire(41, 8, 7, 74), spire(59, 8, 7, 74),
                spire(76, 26, 7, 74)],
               [arch(44, 56, 82, 94), *(box(cx - 1.5, y, cx + 1.5, y + 8) for cx in (24, 41, 59, 76) for y in (46, 58))])
    guggenheim = ([box(6, 82, 94, 92), shell(30, 62, 26, 12, -30), shell(54, 50, 30, 13, 20), shell(70, 64, 24, 11, -15),
                   shell(44, 38, 18, 8, -50), box(78, 30, 86, 84)],
                  [])
    return {"Q245151": lighthouse, "Q244947": aqueduct, "Q33200": mosque, "Q205136": santiago, "Q28471": escorial,
            "Q48435": sagrada, "Q179199": guggenheim}


ICONS = _icons()

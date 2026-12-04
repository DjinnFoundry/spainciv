"""Laws of the «Gaceta de Madrid» as a policy branch of the Unciv mod, «Gaceta de Madrid» (DECISIONS A358-A360,
E668-E670). spain_unciv.py puts its summary into unciv.json's summary.laws; pipeline/play.py writes it into
jsons/Policies.json, its icons into Images/PolicyIcons/ and its texts into the translations. No build(): a helper of
spain_unciv, like spain_unciv_silos; its check() reads the summary back (pipeline check).

What is data and what is convention:
* Data (BOE, pipeline/sources/es/boe_leyes.py): each law's official title, the gazette's number, the date it was
  published and the link to the page of the published text; for a law in the BOE's consolidated legislation, whether
  it is in force and the date its consolidated text was last updated. The short names are the usual ones in Spanish
  history, an editorial choice (E668).
* Conventions (A360, E669): the era, from the year of publication by the same dates as the mod's wonders
  (spain_unciv_wonders.ERA_FROM); each law's effect (LAWS), sized like a member of a base branch; the opener's and the
  finisher's bonuses; the AI's priorities, Tradition's.

Unciv 5.0.1: a mod's policy branch with a new name is added beside the base ones (Ruleset.mergePolicies), so no base
policy changes (A358). The last entry of a branch's `policies` is renamed "<branch> Complete" and becomes the
finisher; a member without `requires` requires only its branch. PolicyManager.isAdoptable honours an "Only available"
unique with its conditionals, which is how a law later than the branch's era waits for its own. Names may not repeat
a base policy, building or wonder, and carry no digits: Unciv would rewrite a year in a name (A185). Policy icons are
PolicyIcons/<name> and the branch's PolicyBranchIcons/<branch>, white silhouettes on transparent, tinted by the picker.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..core.lang import Text, pick, tr
from ..core.raster import circle
from ..core.store import read_web
from ..sources.es.boe_leyes import BOE, CITATION_ES, GAZETTE
from .spain_unciv_silos import BASE_BUILDINGS
from .spain_unciv_wonders import BASE_WONDERS, ERA_NAMES, box, era_of
from .texts_es import date_text

BRANCH = GAZETTE  # the branch's name, the same in both languages
COMPLETE = f"{BRANCH} Complete"  # Unciv's finisher name (Policy.branchCompleteSuffix)
COMPLETE_ES = f"{BRANCH} Completada"  # as Unciv's «Tradition Complete = Tradición Completada»
PRIORITIES = {victory: 5 for victory in ("Neutral", "Cultural", "Diplomatic", "Domination", "Scientific")}  # Tradition's
OPENER_CULTURE = 2
OPENER = [f"[+{OPENER_CULTURE} Culture] [in capital]"]  # a convention: every civilization's capital, not Madrid
COMPLETE_CULTURE_PCT = 10
FINISHER = [f"[+{COMPLETE_CULTURE_PCT}]% [Culture] [in all cities]"]
CULTURAL_VICTORY_BRANCHES = 5  # VictoryTypes.json 5.0.1: "Complete [5] Policy branches", then the Utopia Project
GAZETA_SEARCH = "https://www.boe.es/buscar/gazeta.php"
GAZETA_FROM, GAZETA_TO = 1661, 1959  # the collection's years (gazeta.php: «desde 1661 hasta 1959», its date bounds)
LANGS = ("es", "en")
CITATION = tr(f"{CITATION_ES}.", f"{CITATION_ES}.")  # the licence's wording, in Spanish in both languages

# Unciv 5.0.1's base policies, branches and finishers (android/assets/jsons/Civ V - Gods & Kings/Policies.json): no law
# may take one of these names.
BASE_POLICIES = frozenset({
    "Tradition", "Aristocracy", "Legalism", "Oligarchy", "Landed Elite", "Monarchy", "Tradition Complete",
    "Liberty", "Republic", "Citizenship", "Collective Rule", "Representation", "Meritocracy", "Liberty Complete",
    "Honor", "Warrior Code", "Discipline", "Military Tradition", "Military Caste", "Professional Army",
    "Honor Complete", "Piety", "Organized Religion", "Mandate Of Heaven", "Theocracy", "Reformation", "Free Religion",
    "Piety Complete", "Patronage", "Philantropy", "Aesthetics", "Scholasticism", "Cultural Diplomacy",
    "Educated Elite", "Patronage Complete", "Commerce", "Naval Tradition", "Trade Unions", "Merchant Navy",
    "Mercantilism", "Protectionism", "Commerce Complete", "Rationalism", "Secularism", "Humanism", "Free Thought",
    "Sovereignty", "Scientific Revolution", "Rationalism Complete", "Freedom", "Constitution", "Universal Suffrage",
    "Civil Society", "Free Speech", "Democracy", "Freedom Complete", "Autocracy", "Populism", "Militarism", "Fascism",
    "Police State", "Total War", "Autocracy Complete", "Order", "United Front", "Planned Economy", "Nationalism",
    "Socialism", "Communism", "Order Complete"})

# The uniques a law may use, as Unciv 5.0.1 writes them (core/src/com/unciv/models/ruleset/unique/UniqueType.kt, the
# line of each): tests/test_spain_unciv_leyes.py holds every unique of the branch to one of these.
TEMPLATES = {
    "StatsPerCity": "[stats] [cityFilter]",  # line 42
    "StatsFromTiles": "[stats] from [tileFilter] tiles [cityFilter]",  # line 51
    "StatsFromObject": "[stats] from every [tileFilter/specialist/buildingFilter]",  # line 54
    "StatPercentBonusCities": "[relativeAmount]% [stat] [cityFilter]",  # line 62
    "RoadMaintenance": "[relativeAmount]% maintenance on road & railroads",  # line 163
    "BorderGrowthPercentage": "[relativeAmount]% Culture cost of natural border growth [cityFilter]",  # line 178
    # line 931, triggered on adoption (PolicyManager.adopt), with the speed modifier (line 1095) that every one-time
    # gain of Gods & Kings carries: the amount is Standard speed's, scaled like costs (UniqueFlag.AcceptsSpeedModifier)
    "OneTimeGainStat": "Gain [amount] [civWideStat] <(modified by game speed)>",
    "OnlyAvailable": "Only available <starting from the [era]>",  # lines 346 and 794 (ConditionalStartingFromEra)
}
ONLY_FROM = "Only available <starting from the [{era}]>"


@dataclass(frozen=True)
class Law:
    """A law's place in the picker (row, column), its uniques, the effect in words for the page and why it fits."""
    row: int
    column: int
    uniques: tuple[str, ...]
    effect: Text
    reason: Text


BORDER_PCT, GOLD_ONCE, ROAD_PCT = 25, 300, 33
# Two effects repeat a base policy's (A360): Tradition's opener, [-25]% border growth culture, and Trade Unions', [-33]%
# road and railroad upkeep. Unciv 5.0.1 multiplies such percentages (CityExpansionManager.getCultureToNextTile,
# CivInfoStatsForNextTurn.getTransportationUpkeep), so both together leave the product of the two.
TRADITION_BORDER_PCT, TRADE_UNIONS_ROAD_PCT = 25, 33


def stacked_left(*cuts: int) -> int:
    """The % of a cost left by several Unciv percentage cuts together: they multiply."""
    return round(100 * math.prod(1 - c / 100 for c in cuts))


LAWS = {  # E669: a convention each; the reason says only what the law's official title says
    "provincias": Law(1, 1, (f"[-{BORDER_PCT}]% Culture cost of natural border growth [in all cities]",),
                      tr(f"Las fronteras crecen con un {BORDER_PCT} % menos de cultura",
                         f"Borders grow for {BORDER_PCT}% less culture"),
                      tr("El decreto dividió el territorio en provincias: por eso tus fronteras crecen con menos "
                         "cultura.", "The decree divided the territory into provinces: that is why your borders grow "
                         "for less culture.")),
    "desamortizacion": Law(1, 3, (f"Gain [{GOLD_ONCE}] [Gold] <(modified by game speed)>",),
                           tr(f"{GOLD_ONCE} de oro a velocidad normal, una vez, al adoptarla",
                              f"{GOLD_ONCE} gold at Standard speed, once, on adoption"),
                           tr("El decreto puso en venta los bienes raíces adjudicados a la nación: por eso da oro una "
                              "sola vez.", "The decree put up for sale the real estate awarded to the nation: that is "
                              "why it gives gold only once.")),
    "pesas": Law(1, 5, ("[+1 Gold] from every [Market]",),
                 tr("+1 de oro en cada Mercado", "+1 gold from every Market"),
                 tr("El decreto sancionó la ley de medidas y pesos: por eso cada Mercado da oro.",
                    "The decree enacted the act on measures and weights: that is why every Market gives gold.")),
    "ferrocarriles": Law(2, 1, (f"[-{ROAD_PCT}]% maintenance on road & railroads",),
                         tr(f"Un {ROAD_PCT} % menos de mantenimiento de carreteras y vías férreas",
                            f"{ROAD_PCT}% less maintenance on roads and railroads"),
                         tr("La ley clasificó los ferrocarriles: por eso las vías cuestan menos de mantener.",
                            "The act classified the railways: that is why roads and railroads cost less to keep.")),
    "instruccion": Law(2, 3, ("[+1 Science] from every [Library]",),
                       tr("+1 de ciencia en cada Biblioteca", "+1 science from every Library"),
                       tr("La ley trató de la instrucción pública: por eso cada Biblioteca da ciencia.",
                          "The act dealt with public instruction: that is why every Library gives science.")),
    "montes": Law(2, 5, ("[+1 Production] from [Forest] tiles [in all cities]",),
                  tr("+1 de producción en cada casilla de bosque", "+1 production from every Forest tile"),
                  tr("La ley dispuso la venta y la conservación de los montes del Estado: por eso el bosque da "
                     "producción.", "The act provided for the sale and upkeep of the State's forests: that is why "
                     "forest gives production.")),
    "aguas": Law(3, 1, ("[+1 Food] from [River] tiles [in all cities]",),
                 tr("+1 de comida en cada casilla junto a un río", "+1 food from every tile on a river"),
                 tr("La ley dictó disposiciones sobre la propiedad y el uso de las aguas: por eso da comida en las "
                    "casillas junto a un río.", "The act laid down rules on who owns and uses water: that is why "
                    "tiles on a river give food.")),
    "codigo_civil": Law(3, 3, ("[+1 Happiness] [in all cities]",),
                        tr("+1 de felicidad en cada ciudad", "+1 happiness in every city"),
                        tr("El decreto publicó el Código Civil: por eso cada ciudad está más contenta.",
                           "The decree published the Civil Code: that is why every city is happier.")),
    "parques": Law(3, 5, ("[+1 Culture] from [Hill] tiles [in all cities]",),
                   tr("+1 de cultura en cada casilla de colinas", "+1 culture from every Hill tile"),
                   tr("La ley trató de los parques nacionales de España: por eso las colinas dan cultura.",
                      "The act dealt with Spain's national parks: that is why hills give culture.")),
}
CONVENTION = tr("El efecto y la era son una convención del juego.", "The effect and the era are a game convention.")


def era(published: str) -> str:
    """A law's Unciv era, from its year of publication (spain_unciv_wonders.ERA_FROM, A360)."""
    return era_of(date.fromisoformat(published).year)


# Unciv reads [ ] as placeholders, { } as nested translations and < > as conditionals, and draws « » as [ ] (A185)
UNCIV_MARKUP = str.maketrans({"«": "‘", "»": "’", "[": "(", "]": ")", "{": "(", "}": ")", "<": "‹", ">": "›"})
MARKUP = re.compile(r"[\[\]{}<>«»]")


def official_title(title: str) -> str:
    """The BOE's title as the Civilopedia quotes it, without a character Unciv would read as markup (UNCIV_MARKUP)."""
    return title.translate(UNCIV_MARKUP)


def pedia(law: dict) -> list[Text]:
    """The Civilopedia lines of a law (A359): when it was published, its official title (Spanish in both languages),
    whether it is in force and the date of its consolidated text (only when the API has it), why its effect, that the
    effect and the era are conventions, the link to the published text and the BOE's citation."""
    published = date_text(date.fromisoformat(law["published"]))
    title = official_title(law["title"])
    lines = [tr(f"Se publicó en la {GAZETTE} el {published['es']}.", f"Published in the {GAZETTE} on {published['en']}."),
             tr(f"Título oficial: “{title}”", f"Official title: “{title}”")]
    if law["in_force"]:
        updated = date_text(date.fromisoformat(law["updated"]))
        lines.append(tr(f"Sigue en vigor según el BOE; su texto consolidado es informativo y se actualizó el "
                        f"{updated['es']}.", f"Still in force according to the BOE; its consolidated text is for "
                        f"information only and was last updated on {updated['en']}."))
    return lines + [LAWS[law["id"]].reason, CONVENTION,
                    tr("Texto publicado en la Gaceta", "Text as published in the Gaceta"),
                    CITATION]


def links(law: dict) -> dict[int, str]:
    """Line index → link of a law's Civilopedia lines: the in-force line to the consolidated text, the next to last
    to the published text and the last to the BOE."""
    n = len(law["pedia"])
    out = {n - 2: law["doc_url"], n - 1: BOE}
    if law["in_force"]:
        out[2] = law["consolidated_url"]
    return out


def branch_pedia() -> list[Text]:
    """The branch's Civilopedia lines: where the laws were published, the BOE's historical collection (linked to its
    search) and what is convention."""
    return [tr(f"Todas las leyes de esta rama se publicaron en la {GAZETTE}.",
               f"Every law in this branch was published in the {GAZETTE}."),
            tr(f"El BOE guarda la Gaceta en su colección histórica, que reúne los diarios oficiales desde {GAZETA_FROM}.",
               f"The BOE keeps the Gaceta in its historical collection, which holds the official gazettes since "
               f"{GAZETA_FROM}."),
            tr("Las eras, los efectos y las prioridades de la IA son convenciones del juego.",
               "The eras, the effects and the AI's priorities are game conventions."),
            CITATION]


def summary(interim: dict) -> dict:
    """unciv.json's summary.laws from the boe_leyes interim (load_interim): each law's BOE facts, its era, uniques and
    place, and the Civilopedia lines in each language."""
    branch_era = era(min(x["published"] for x in interim["laws"]))
    laws = []
    for x in interim["laws"]:
        c = x["consolidated"]
        law = {"id": x["id"], "name": Text(**x["name"]), "boe": x["boe"], "title": x["title"],
               "number": x["number"], "published": x["published"], "signed": c and c["signed"],
               "in_force": c["in_force"] if c else None, "updated": c and c["updated"], "doc_url": x["doc_url"],
               "consolidated_url": c and c["url"], "era": era(x["published"])}
        spec = LAWS[x["id"]]
        later = [ONLY_FROM.format(era=law["era"])] if law["era"] != branch_era else []
        law |= {"uniques": [*spec.uniques, *later],
                "row": spec.row, "column": spec.column, "effect": spec.effect}
        laws.append(law | {"pedia": pedia(law)})
    if [x["id"] for x in laws] != list(LAWS):
        raise ValueError(f"the laws of boe_leyes are not LAWS: {[x['id'] for x in laws]}")
    if all(x["era"] == branch_era for x in laws):
        raise ValueError(f"no law is later than the {branch_era}: the page and the README name the later era")
    return {"branch": BRANCH, "era": branch_era, "priorities": PRIORITIES, "opener": OPENER, "complete": FINISHER,
            "branch_pedia": branch_pedia(), "retrieved": interim["retrieved"], "laws": laws}


def civilopedia_json(lines: list[Text], linked: dict[int, str]) -> list[dict]:
    """Civilopedia lines in the mod's language, each with its link if `linked` has one for its index."""
    return [{"text": pick(line, "en"), **({"link": linked[k]} if k in linked else {})} for k, line in enumerate(lines)]


def policies_json(s: dict) -> list[dict]:
    """jsons/Policies.json: the branch, its laws and its finisher (the last entry, renamed by Unciv)."""
    member = lambda law: {"name": pick(law["name"], "en"), "row": law["row"], "column": law["column"],
                          "uniques": law["uniques"], "civilopediaText": civilopedia_json(law["pedia"], links(law))}
    branch_links = {1: GAZETA_SEARCH, len(s["branch_pedia"]) - 1: BOE}
    return [{"name": s["branch"], "era": s["era"], "priorities": s["priorities"], "uniques": s["opener"],
             "civilopediaText": civilopedia_json(s["branch_pedia"], branch_links),
             "policies": [*map(member, s["laws"]), {"name": COMPLETE, "uniques": s["complete"]}]}]


def translations(s: dict, lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the laws' names, the finisher and every Civilopedia line, where they differ."""
    texts = [*s["branch_pedia"], *(t for law in s["laws"] for t in (law["name"], *law["pedia"]))]
    pairs = [(pick(t, "en"), pick(t, lang)) for t in texts] + [(COMPLETE, COMPLETE_ES if lang == "es" else COMPLETE)]
    return [(a, b) for a, b in pairs if a != b]


def era_name(era_key: str, lang: str) -> str:
    return ERA_NAMES[era_key] if lang == "es" else era_key


# --- the icons: white silhouettes in a 100 px square (y down), as (shapes, holes) -----------------------------------


def _tree(cx: float, top: float, bottom: float, half: float) -> list[list[tuple[float, float]]]:
    tiers = [[(cx, top + k * 18), (cx + half - 6 * (2 - k), top + 26 + k * 18), (cx - half + 6 * (2 - k), top + 26 + k * 18)]
             for k in range(3)]
    return [*tiers, box(cx - 6, top + 70, cx + 6, bottom)]


def icon_shapes(law_id: str) -> tuple[list, list]:
    """A law's icon: a map grid (provinces), a coin (sale), a scale (weights), rails (railways), an open book
    (instruction), a tree (forests), a drop (water), a columned front (code) and a peak (parks)."""
    if law_id == "provincias":
        return [box(8, 8, 92, 92)], [box(14 + 27 * i, 14 + 27 * j, 37 + 27 * i, 37 + 27 * j)
                                      for i in range(3) for j in range(3) if (i, j) != (1, 1)]
    if law_id == "desamortizacion":
        return [circle(50, 50, 42, 40)], [box(44, 24, 56, 76), box(34, 36, 66, 44), box(34, 56, 66, 64)]
    if law_id == "pesas":
        pan = lambda cx: [(cx - 20, 58), (cx + 20, 58), (cx + 12, 70), (cx - 12, 70)]
        cords = lambda cx: [(cx - 1, 22), (cx + 1, 22), (cx + 19, 58), (cx - 19, 58)]
        return [box(47, 10, 53, 86), box(30, 86, 70, 94), box(10, 20, 90, 26), cords(18), cords(82), pan(18), pan(82)], \
            [[(cx - 15, 56), (cx + 15, 56), (cx + 1, 28), (cx - 1, 28)] for cx in (18, 82)]
    if law_id == "ferrocarriles":
        rails = [[(30, 4), (36, 4), (24, 96), (14, 96)], [(64, 4), (70, 4), (86, 96), (76, 96)]]
        sleepers = [box(26 - 3 * k, 12 + 20 * k, 74 + 3 * k, 18 + 20 * k) for k in range(5)]
        return rails + sleepers, []
    if law_id == "instruccion":
        return [[(4, 24), (48, 30), (48, 86), (4, 80)], [(52, 30), (96, 24), (96, 80), (52, 86)]], \
            [box(12, 38 + 12 * k, 40, 42 + 12 * k) for k in range(3)] + [box(60, 38 + 12 * k, 88, 42 + 12 * k)
                                                                         for k in range(3)]
    if law_id == "montes":
        return _tree(50, 4, 96, 40), []
    if law_id == "aguas":
        drop = [(50, 4)] + [(50 + 32 * math.cos(math.pi * a / 12), 62 + 32 * math.sin(math.pi * a / 12))
                            for a in range(-1, 14)]
        return [drop], [[(36, 64), (42, 64), (48, 80), (44, 82)]]
    if law_id == "codigo_civil":
        return [[(4, 30), (50, 6), (96, 30)], box(8, 32, 92, 38), box(8, 86, 92, 94),
                *(box(14 + 20 * k, 40, 26 + 20 * k, 84) for k in range(4))], []
    if law_id == "parques":
        return [[(2, 92), (38, 22), (58, 56), (70, 40), (98, 92)]], [[(38, 22), (48, 42), (42, 38), (36, 44), (30, 38)]]
    raise KeyError(law_id)


def branch_icon_shapes() -> tuple[list, list]:
    """The branch's icon: a gazette's front page with its corner folded, the masthead and two columns of lines open."""
    page = [(14, 6), (70, 6), (86, 22), (86, 94), (14, 94)]
    lines = [box(22 + 32 * c, 36 + 10 * k, 46 + 32 * c, 40 + 10 * k) for c in range(2) for k in range(5)]
    return [page], [box(22, 14, 62, 26), [(70, 6), (70, 22), (86, 22)], *lines]


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's laws: names without digits, of two words or more, and no base policy's, building's or wonder's;
    unique places; the era rule; the in-force line only from the API (null when the API has no such law); no Unciv
    markup in the Civilopedia. Nothing without an Unciv map."""
    web = Path(web_dir)
    if not (web / "unciv.json").exists():
        return []
    s = read_web(web, "unciv.json", LANGS)["summary"].get("laws")
    if not s:
        return [("FAIL", "unciv.json: no summary.laws")]
    fails = []
    taken = BASE_POLICIES | BASE_BUILDINGS | BASE_WONDERS
    for law in s["laws"]:
        for lang in LANGS:
            name = pick(law["name"], lang)
            if re.search(r"\d", name) or len(name.split()) < 2:
                fails.append(f"{name}: a digit or a single word")
        if pick(law["name"], "en") in taken:
            fails.append(f"{pick(law['name'], 'en')} is a base name")
        if law["era"] != era(law["published"]) or (ONLY_FROM.format(era=law["era"]) in law["uniques"]) != (law["era"] != s["era"]):
            fails.append(f"{law['boe']}: era {law['era']} breaks the rule")
        in_force_line = any("informativo" in pick(t, "es") for t in law["pedia"])
        if in_force_line != bool(law["in_force"]) or (law["in_force"] is None) != (law["updated"] is None):
            fails.append(f"{law['boe']}: the in-force line does not follow the API")
        if any(MARKUP.search(pick(t, lang)) for t in law["pedia"] for lang in LANGS):
            fails.append(f"{law['boe']}: Unciv markup in the Civilopedia")
    if len({(x["row"], x["column"]) for x in s["laws"]}) != len(s["laws"]):
        fails.append("two laws share a place in the picker")
    if fails:
        return [("FAIL", f"unciv.json laws: {'; '.join(fails)}")]
    in_force = [x["boe"] for x in s["laws"] if x["in_force"]]
    return [("PASS", f"unciv.json laws: {len(s['laws'])} in «{s['branch']}», {s['laws'][0]['published'][:4]}-"
                     f"{s['laws'][-1]['published'][:4]}, in force {in_force or 'none'}")]

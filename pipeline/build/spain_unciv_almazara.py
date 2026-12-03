"""The Unciv mod's olive chain (DECISIONS A157, E428): olives on the map, a mill that turns them into olive oil, and the
oil as a luxury to trade. A helper without build(): pipeline/build/unciv.py merges MOD_RESOURCES, spain_unciv.py places
the olives (CROP_RESOURCES, the census rule of wheat and cotton, E154) and writes `summary()` into unciv.json, and
pipeline/play.py adds the building to jsons/Buildings.json and its texts to the Spanish translation.

* **Olives** («Aceitunas»), a bonus resource on plains, grassland and hills, improved by a plantation; it does not
  generate on other maps. Placed on the agricultural comarcas with OLIVE_TIMES Spain's hectares of olive grove per km²
  (Censo Agrario 2020), on tiles left free. Real data: where the groves are.
* **Olive Oil** («Aceite de oliva»), a luxury with no terrain, as Unciv's own Jewelry and Porcelain: only a building
  makes it.
* **Olive Mill** («Almazara»), not a wonder: a city with an improved Olives tile in reach can build it (the
  requiredNearbyImprovedResources of Unciv's Stable); it provides one Olive Oil (the "Provides" unique of Unciv's
  Recycling Center) and one more production on each Olives tile of the city. Technology (Calendar, the one Plantation
  needs), cost, maintenance and effects are game conventions. Every city near olives can make the oil, and trading
  spare copies is the export step.

The Civilopedia gives the oil the mills of Spain and of Jaén made in the SIMO campaign (simo_aceite), one rounded figure
a line (A128), with the source and campaign on the last line.
"""

from __future__ import annotations

from ..core.lang import Text, tr
from .game_copy import rounded

OLIVES, OIL, MILL = "Olives", "Olive Oil", "Olive Mill"
OLIVE_LABELS = ["1.3.7 Olivar"]  # ine_censo_cultivos
OLIVE_TIMES = 4.0  # times Spain's hectares of olive grove per km², the wheat and cotton rule (E154)
TOP_PROVINCE = "23"  # Jaén, the province whose figure the Civilopedia gives
TECH = "Calendar"  # the technology Unciv's Plantation needs
MAINTENANCE = 1
OIL_AMOUNT = 1
PRODUCTION = 1

MOD_RESOURCES = {
    OLIVES: {
        "resourceType": "Bonus", "terrainsCanBeFoundOn": ["Plains", "Grassland", "Hill"], "food": 1,
        "improvement": "Plantation", "improvementStats": {"production": 1}, "uniques": ["Doesn't generate naturally"],
    },
    OIL: {"resourceType": "Luxury", "gold": 2, "uniques": ["Doesn't generate naturally"]},
}
NAMES = {OLIVES: tr("Aceitunas", "Olives"), OIL: tr("Aceite de oliva", "Olive Oil"), MILL: tr("Almazara", "Olive Mill")}


def summary(simo: dict) -> dict:
    """unciv.json summary.olive_mill: the campaign, the tonnes the Civilopedia rounds, and its lines in each language."""
    spain = simo["spain"]["milled_t"]
    top = next(u for u in simo["units"] if u["provinces"] == [TOP_PROVINCE])
    return {"campaign": simo["campaign"], "milled_t": spain, "top_province": TOP_PROVINCE, "top_milled_t": top["milled_t"],
            "olive_times": OLIVE_TIMES, "tech": TECH, "texts": {"pedia": pedia(simo["campaign"], spain, top["milled_t"])}}


def pedia(campaign: str, spain_t: float, top_t: float) -> list[Text]:
    """The mill's Civilopedia lines: two figures, one a line, the rule, and the source with the campaign."""
    r = lambda x: tr(rounded(x, "es", feminine=True), rounded(x, "en", feminine=True))
    return [
        tr("Las almazaras de España molieron {t} toneladas de aceite en una campaña.",
           "Spain's mills made {t} tonnes of olive oil in one campaign.").format(t=r(spain_t)),
        tr("Las de Jaén, {t}.", "Those of Jaén, {t}.").format(t=r(top_t)),
        tr("La construye una ciudad con aceitunas mejoradas en su territorio. Da aceite de oliva para comerciar y más "
           "producción en sus casillas de aceitunas: es una convención del juego.",
           "A city with improved olives in its territory can build it. It gives olive oil to trade and more production "
           "on its olive tiles: a game convention."),
        tr("Fuente: SIMO, Ministerio de Agricultura, Pesca y Alimentación; campaña {c}.",
           "Source: SIMO, Ministry of Agriculture, Fisheries and Food; {c} campaign.").format(c=campaign),
    ]


def building_json(entry: dict) -> dict:
    """The Olive Mill of jsons/Buildings.json (Unciv 5.0.1's building schema), its Civilopedia in English."""
    return {
        "name": MILL, "maintenance": MAINTENANCE, "hurryCostModifier": 25,
        "requiredNearbyImprovedResources": [OLIVES], "requiredTech": TECH,
        "uniques": [f"Provides [{OIL_AMOUNT}] [{OIL}]", f"[+{PRODUCTION} Production] from [{OLIVES}] tiles [in this city]"],
        "civilopediaText": [{"text": line["en"]} for line in entry["texts"]["pedia"]],
    }


def translations(entry: dict, lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the names and the Civilopedia lines."""
    return [(t["en"], t[lang]) for t in (*NAMES.values(), *entry["texts"]["pedia"])]

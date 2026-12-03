"""Nursery schools as a building a city can build in the Unciv mod, «Escuela infantil» / "Nursery school" (DECISIONS
A268-A269, E571). spain_unciv.py puts its figures (summary) into unciv.json's summary.nursery_school; pipeline/play.py
writes it into jsons/Buildings.json, its icon into the atlas and its texts into the translations. No build(): a helper
of spain_unciv, like spain_unciv_silos; its check() reads the summary back (pipeline check).

What is data and what is convention:
* Data (the Ministry of Education's net enrolment rates, sources/es/educabase_escolarizacion.py): the share of
  children aged 0 to 2, at 2 and under one who go to a nursery school in Spain, and the community with the highest
  0-2 rate, given rounded in the Civilopedia (game_copy, A128/A129), with the latest school year and whether it is an
  avance. The figures follow the latest year: the lines are written from the data.
* Conventions: the technology (Scientific Theory, the Public School's, because the statistic counts only the nursery
  schools the education administration authorises), its cost (none given, so Unciv takes its technology column's
  buildingCost, 300), its maintenance and its effect, ten per cent more growth in the city (UniqueType.GrowthPercentBonus
  in Unciv 5.0.1, "[relativeAmount]% growth [cityFilter]", the same amount as the Fertility Rites pantheon). The
  Civilopedia says the effect is a game convention: the data say nothing about nursery schools and births.

Unciv 5.0.1 (android/assets/jsons/Civ V - Gods & Kings/Buildings.json, Techs.json, Beliefs.json; Spanish.properties
for «Teoría científica» and «Escuela Pública»): a mod building with a base building's name replaces it, so the name is
checked against all of them (spain_unciv_silos.BASE_BUILDINGS and spain_unciv_wonders.BASE_WONDERS).
"""

from __future__ import annotations

from pathlib import Path

from ..core.lang import Text, pick, tr
from ..core.store import read_web
from ..sources.es.educabase_escolarizacion import HOMEPAGE
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES
from . import game_copy, lens_files
from .spain_escuela_infantil import LENS_ID, SOURCES, rates  # noqa: F401  (SOURCES: spain_unciv.REQUIRES)
from .spain_unciv_silos import BASE_BUILDINGS, LANGS
from .spain_unciv_wonders import BASE_WONDERS, box

NAME = tr("Escuela infantil", "Nursery school")
TECH = "Scientific Theory"  # Techs.json column 9 (Industrial era), buildingCost 300: the Public School's technology
TECH_NAME = tr("Teoría científica", "Scientific Theory")  # Unciv's Spanish (Spanish.properties)
LIKE = tr("Escuela Pública", "Public School")
COST_STANDARD = 300  # the column's buildingCost: the building has no "cost" of its own, like the grain silo
GROWTH_PCT = 10  # the Fertility Rites pantheon's amount (Beliefs.json)
GROWTH = "[+{pct}]% growth [in this city]"  # UniqueType.GrowthPercentBonus
FIELDS = {"maintenance": 1, "hurryCostModifier": 25, "requiredTech": TECH, "uniques": [GROWTH.format(pct=GROWTH_PCT)]}
SOURCE_LINE = 6  # the Civilopedia line that cites the source and links the INEE's indicator page


def summary(data: dict) -> dict:
    """unciv.json's summary.nursery_school from the educabase_escolarizacion interim (load_interim): the Ministry's
    rates as published (%), the conventions and the Civilopedia lines in each language."""
    year = data["latest"]
    spain, comms = rates(data)
    top = min(comms, key=lambda c: (-comms[c], c))
    s = {"name": NAME, "tech": TECH, "cost_standard": COST_STANDARD, "growth_pct": GROWTH_PCT, "year": year,
         "avance": data["avance"], "nation_0_2": spain, "age_lt1": data["ages"]["lt1"]["nation"][year],
         "age_2": data["ages"]["2"]["nation"][year], "top": {"code": top, "value": comms[top]}}
    return s | {"pedia": pedia(s)}


def worded(es: str, en: str, figure) -> Text:
    """A line in each language with its one figure, `figure(lang)`, in place of {f}."""
    return Text(es=es.format(f=figure("es")), en=en.format(f=figure("en")))


def pedia(s: dict) -> list[Text]:
    """The Civilopedia lines, one rounded figure each (A128): Spain at 0-2, at 2 and under one, the highest community,
    what is convention and why this technology, what the figure leaves out, and the source."""
    year = tr("curso {y} (avance)", "school year {y} (provisional)") if s["avance"] else tr("curso {y}", "school year {y}")
    top = COMMUNITY_NAMES[s["top"]["code"]]
    return [
        worded("En España va a una escuela infantil {f} de los niños de 0 a 2 años.",
               "In Spain {f} of children aged 0 to 2 attend a nursery school.",
               lambda l: game_copy.share_words(s["nation_0_2"] / 100, l)),
        worded("Con 2 años va {f}.", "At age 2, {f} attend.", lambda l: game_copy.share_words(s["age_2"] / 100, l)),
        worded("Antes de cumplir el año va {f}.", "Before their first birthday, {f} attend.",
               lambda l: game_copy.share_words(s["age_lt1"] / 100, l, feminine=False)),
        worded("La comunidad con la tasa más alta es " + top["es"] + ", {f}.",
               "The community with the highest rate is " + top["en"] + ", at {f}.",
               lambda l: game_copy.rounded_pct(s["top"]["value"] / 100, l)),
        tr(f"Tecnología, coste y efecto son una convención del juego: la ciudad crece un {GROWTH_PCT} % más deprisa.",
           f"Technology, cost and effect are a game convention: the city grows {GROWTH_PCT}% faster."),
        tr("Pide {tech}, como la {like}, porque la estadística solo cuenta las escuelas infantiles que autoriza la "
           "administración educativa; las guarderías sin esa autorización y los niños cuidados en casa no cuentan.",
           "It needs {tech}, like the {like}, because the statistic counts only the nursery schools the education "
           "administration authorises; nurseries without that authorisation and children cared for at home are not "
           "counted.").format(tech=TECH_NAME, like=LIKE),
        tr("Cifras: Ministerio de Educación, Formación Profesional y Deportes, Estadística de las Enseñanzas no "
           "universitarias, {y}.",
           "Figures: Ministry of Education, Vocational Training and Sports, Estadística de las Enseñanzas no "
           "universitarias, {y}.").format(y=year.format(y=s["year"])),
    ]


def building_json(s: dict) -> dict:
    """The building's entry in jsons/Buildings.json: its fields and its Civilopedia lines, the source's linking to the
    INEE's page of the indicator."""
    return {"name": pick(s["name"], "en"), **FIELDS,
            "civilopediaText": [{"text": pick(line, "en"), **({"link": HOMEPAGE} if k == SOURCE_LINE else {})}
                                for k, line in enumerate(s["pedia"])]}


def translations(s: dict, lang: str) -> list[tuple[str, str]]:
    """(English, `lang`) of the building's name and Civilopedia lines."""
    return [(pick(text, "en"), pick(text, lang)) for text in (s["name"], *s["pedia"])]


def icon_shapes() -> tuple[list, list]:
    """The icon in a 100 px square (y down), as (shapes, holes): a low house under a pitched roof, a round window in
    its gable and a small door."""
    window = [(50 + 8 * c, 42 + 8 * s) for c, s in ((1, 0), (0.92, 0.38), (0.71, 0.71), (0.38, 0.92), (0, 1),
                                                    (-0.38, 0.92), (-0.71, 0.71), (-0.92, 0.38), (-1, 0),
                                                    (-0.92, -0.38), (-0.71, -0.71), (-0.38, -0.92), (0, -1),
                                                    (0.38, -0.92), (0.71, -0.71), (0.92, -0.38))]
    shapes = [box(14, 52, 86, 94), [(4, 56), (50, 14), (96, 56)]]
    holes = [window, box(42, 70, 58, 94), box(22, 64, 34, 76), box(66, 64, 78, 76)]
    return shapes, holes


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's nursery school: its name is no base building's or wonder's, and its figures are the Ministry's as
    the nursery school lens shows them (its escolarizacion block). Nothing without an Unciv map."""
    web = Path(web_dir)
    if not (web / "unciv.json").exists():
        return []
    s = read_web(web, "unciv.json", LANGS)["summary"].get("nursery_school")
    if not s:
        return [("FAIL", "unciv.json: no summary.nursery_school")]
    en, fails = pick(s["name"], "en"), []
    if en in BASE_BUILDINGS | BASE_WONDERS:
        fails.append(f"{en} would replace Unciv's own building of that name")
    lenses = lens_files.load(web, optional=True)
    lens = next((l for l in (lenses or {}).get("lenses", []) if l["id"] == LENS_ID), None)
    if lens is not None:
        e = lens["escolarizacion"]
        if (s["year"], s["avance"], s["nation_0_2"]) != (e["year"], e["avance"], e["nation"]) \
                or s["top"]["value"] != max(e["communities"].values()) or s["top"]["code"] not in COMMUNITIES:
            fails.append("its figures are not the nursery school lens's")
    if fails:
        return [("FAIL", f"unciv.json nursery school: {'; '.join(fails)}")]
    return [("PASS", f"unciv.json nursery school: «{en}», {s['tech']}, +{s['growth_pct']}% growth, Spain "
                     f"{s['nation_0_2']} % of children aged 0-2 in {s['year']}")]

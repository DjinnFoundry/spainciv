"""The great people of the Unciv mod take the names of great people born in Spain (DECISIONS A315): when Andalucía
gets a Great Scientist and has a list of its own of scientists (MIN_NAMES names or more), the unit is named after a
scientist, physician or philosopher born in what is now Andalucía; without one, after one born anywhere in Spain.
spain_unciv.py writes summary.great_people; pipeline/play.py writes jsons/UnitNameGroups.json, the Spanish of the group
names and of their Civilopedia, and the page's section (MOD_FEATURES, PAGE_FEATURES). No build(): a helper of
spain_unciv.

What is data and what is convention:
* Data (the wikidata_personajes interim, Wikidata CC0, and personajes.json, the lens «Grandes personajes», which keeps
  the people born in today's Spain): each person's name, whether Wikidata gives a date of death, the person's
  categories (`kinds`), the primary one and the class that decided it (`role`), the Nobel Prizes (`prizes`), and the
  autonomous community each birthplace is in by Wikidata's P131 chain (`community`).
* Conventions: only the dead, with MIN_SITELINKS sitelinks or more (the same cut for everybody, so the lists keep the
  best known); the group by the primary category (GROUPS: soldiers are Generals), a Nobel laureate by the prize
  (PRIZE_GROUPS: Literature an Artist; Physics, Chemistry, Medicine a Scientist) and, for Peace or Economics, by the
  first of the other categories that has a group; a monarch, rebel or conquistador by the first other category that has
  a group (BY_OTHER), else left out; a saint or a blessed only (PROPHET_STATUSES). David's calls (A315): no category is
  vetoed, and Wikidata's military categories do not tell the navy apart, so every soldier is a General, none an
  Admiral. A person goes in a community's list only
  when Wikidata puts every birthplace in that one community (Spain itself, as a birthplace, says nothing): with
  birthplaces in two communities, or one in none (a Roman town, al-Andalus, a second birthplace abroad), the name goes
  in Spain's list only (`spain_only`). A community has a list of its own in a group from MIN_NAMES names. Two people
  with the same name make one name, the most famous's (the lens order).

Unciv 5.0.1 (UniqueTriggerActivation.kt, OneTimeUnitGetsName): a great person takes a random name not yet taken in the
game from the groups whose name or tag is its unit's group (G&K's Units.json: Scientist, Engineer, Artist, Merchant,
Prophet, General, Admiral, Khan) and whose `Only available` / `Unavailable` lines let its civilization through. A mod's
group replaces the base group of that name (Ruleset.kt: unitNameGroups.putAll). So Spain's list replaces each of the
six base groups the mod fills (the Great General, and Mongolia's Khan, which replaces it, both take the General group:
G&K's Units.json, "[This Unit] gets a name from the [General] group"), with an `Unavailable` line for every community
that has its own list, and a community's list is a group tagged with the base group's name, `Only available` to that
community. Admiral keeps Unciv's names. The Civilopedia lists a group under «Unit Names» with a Wikipedia search link for each name
(UnitNameGroup.getCivilopediaTextLines).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from ..core.lang import Text, num, pick, tr
from ..core.store import load_interim, read_web
from ..sources.es.personajes import KIND_IDS, KINDS, SPAIN
from . import unciv_events as ev
from .spain_unciv_silos import LANGS


@dataclass(frozen=True)
class Group:
    """One of G&K's name groups (`unciv`), the lens categories whose people it takes, and how the texts name them."""
    unciv: str
    categories: tuple[str, ...]
    plural: Text  # the group's list, «Científicos de Andalucía»
    kinds: Text  # its categories, as the Civilopedia says them


GROUPS = (
    Group("Scientist", ("scientists", "physicians", "philosophers"), tr("Científicos", "Scientists"),
          tr("científicos, médicos y filósofos", "scientists, physicians and philosophers")),
    Group("Engineer", ("engineers", "architects"), tr("Ingenieros", "Engineers"),
          tr("inventores, ingenieros y arquitectos", "inventors, engineers and architects")),
    # G&K's Artist list mixes painters, writers and composers too.
    Group("Artist", ("artists", "writers", "musicians"), tr("Artistas", "Artists"),
          tr("pintores, escultores, escritores y músicos", "painters, sculptors, writers and musicians")),
    Group("Merchant", ("merchants",), tr("Comerciantes", "Merchants"),
          tr("empresarios y comerciantes", "business people and merchants")),
    Group("Prophet", ("religious",), tr("Santos y beatos", "Saints and Blessed"),
          tr("santos y beatos", "saints and blessed")),
    Group("General", ("military",), tr("Militares", "Soldiers"),
          tr("militares y jefes militares", "military officers and leaders")),
)
BY_CATEGORY = {c: g for g in GROUPS for c in g.categories}
BY_NAME = {g.unciv: g for g in GROUPS}
PROPHET = "Prophet"
NOBEL = "nobel"  # a prize, not a trade: the person goes by the prize, or by the next category
# The Nobel Prizes that name a group: Literature; Physics, Chemistry, Physiology or Medicine. Peace and Economics do not.
PRIZE_GROUPS = {"Q37922": "Artist", "Q38104": "Scientist", "Q44585": "Scientist", "Q80061": "Scientist"}
# Categories with no group of their own: the person goes by the first other category that has one (A315).
BY_OTHER = frozenset({"monarchs", "rebels", "conquistadors"})
MIN_SITELINKS = 15  # convention (A315): the same relevance cut for everybody, Wikidata's sitelinks of the person
# Categories with no group: navigators and explorers (they mix explorers, privateers and pirates, who are not admirals,
# and Unciv's Admiral list already has Spanish admirals), film, singers and athletes (no great person of theirs in Unciv).
NO_GROUP = frozenset({"explorers", "film", "singers", "athletes"})
# The canonization statuses (P411) of the source's religious rules: saint, Catholic saint, canonized saint, blessed.
PROPHET_STATUSES = frozenset(r.cls for k in KINDS for r in k.rules if r.prop == "P411")
MIN_NAMES = 10  # convention: a community's list of its own in a group needs this many names
UNCIV_SYNTAX = re.compile(r"[0-9\[\]{}<>]")  # Unciv reformats a digit and parses the brackets of a name
HIDDEN = ev.HIDDEN


def group_of(person: dict) -> tuple[str | None, str]:
    """(G&K group, why) of an interim person: the group, or None and the reason it has none (summary.left_out)."""
    if not person["dead"]:
        return None, "alive"
    if person["sitelinks"] < MIN_SITELINKS:
        return None, "few_sitelinks"
    primary = person["primary"]
    # A prize or a category with no group: the prize's group (a Nobel), or the first other category's; neither is a
    # canonization, so never Prophet.
    other = lambda: next((BY_CATEGORY[k].unciv for k in person["kinds"]
                          if k in BY_CATEGORY and BY_CATEGORY[k].unciv != PROPHET), None)
    if primary == NOBEL:
        g = next((PRIZE_GROUPS[q] for q in person.get("prizes", ()) if q in PRIZE_GROUPS), None) or other()
        return g, "" if g else "other_categories"
    if primary in BY_OTHER:
        g = other()
        return g, "" if g else "other_categories"
    g = BY_CATEGORY.get(primary)
    if g is None:
        return None, "other_categories"
    if g.unciv == PROPHET and person["role"] not in PROPHET_STATUSES:
        return None, "not_canonized"
    return g.unciv, ""


def birth_community(person: dict) -> tuple[str | None, str]:
    """(INE code, "") of the one community Wikidata puts every birthplace of an interim person in (Spain itself, as a
    birthplace, does not count), or (None, why): "several" communities, or a birthplace in "none" (a Roman town,
    al-Andalus, a second birthplace abroad)."""
    codes = {b["community"] for b in person["birthplaces"] if b["qid"] != SPAIN}
    if not codes or None in codes:
        return None, "none"
    if len(codes) > 1:
        return None, "several"
    return codes.pop(), ""


def summary(interim: dict, people_doc: dict, nations: list[dict]) -> dict:
    """unciv.json's summary.great_people from the wikidata_personajes interim (its data), personajes.json and the mod's
    nations: one row per name in the lens order, [name, group, the community's code when its list of its own takes it,
    or None, QID], the births by community and group, who goes in Spain's list only, by reason, and who is left out, by
    reason."""
    unknown = set(KIND_IDS) - set(BY_CATEGORY) - BY_OTHER - NO_GROUP - {NOBEL}
    if unknown:
        raise ValueError(f"categories with no rule for the mod's names: {sorted(unknown)}")
    by_qid = {p["qid"]: p for p in interim["people"]}
    left_out, seen, kept = Counter({k: 0 for k in ("alive", "few_sitelinks", "other_categories", "not_canonized",
                                                  "same_name")}), set(), []
    for p in people_doc["people"]:
        group, why = group_of(by_qid[p["qid"]])
        if group is None:
            left_out[why] += 1
            continue
        if p["name"] in seen:
            left_out["same_name"] += 1
            continue
        if UNCIV_SYNTAX.search(p["name"]):
            raise ValueError(f"{p['name']!r} ({p['qid']}): Unciv would rewrite a digit or read a bracket")
        seen.add(p["name"])
        kept.append((p["name"], group, *birth_community(by_qid[p["qid"]]), p["qid"]))
    counts, spain_only = defaultdict(Counter), Counter({"several": 0, "none": 0})
    for _, group, code, why, _ in kept:
        if code is None:
            spain_only[why] += 1
        else:
            counts[code][group] += 1
    majors = {n["code"] for n in nations if not n["city_state"]}
    own = lambda code, group: code in majors and counts[code][group] >= MIN_NAMES
    return {"vintage": interim["retrieved"], "min_names": MIN_NAMES, "min_sitelinks": MIN_SITELINKS,
            "groups": [{"group": g.unciv, "categories": list(g.categories)} for g in GROUPS],
            "people": [[name, group, code if own(code, group) else None, q] for name, group, code, _, q in kept],
            "counts": {code: {g.unciv: counts[code][g.unciv] for g in GROUPS if counts[code][g.unciv]}
                       for code in sorted(counts)},
            "spain_only": dict(spain_only), "left_out": dict(left_out), "texts": TEXTS}


TEXTS = {
    "spain": tr("{n} nombres de {kinds} nacidos en lo que hoy es España.",
                "{n} names of {kinds} born in what is now Spain."),
    "community": tr("{n} nombres de {kinds} nacidos en lo que hoy es {nation}.",
                    "{n} names of {kinds} born in what is now {nation}."),
    "list_of": tr("{plural} de {nation}", "{plural} of {nation}"),
    "rule": tr("Convención del juego: solo personas fallecidas y con {sitelinks} enlaces o más en Wikidata a "
               "Wikipedias y otros proyectos (sitelinks), la misma vara para todos.",
               "A game convention: only people who have died and have {sitelinks} or more links in Wikidata to "
               "Wikipedias and other projects (sitelinks), the same cut for everybody."),
    "prophet": tr("Solo santos y beatos: la Iglesia católica los canonizó o los beatificó.",
                  "Only saints and blessed: the Catholic Church canonized or beatified them."),
    "spain_rule": tr("Una comunidad con {min} nombres o más en este grupo tiene lista propia y no usa esta; las demás "
                     "civilizaciones, sí.",
                     "A community with {min} or more names in this group has a list of its own and does not use this "
                     "one; every other civilization does."),
    "own_rule": tr("Lista propia porque la comunidad tiene {min} nombres o más en este grupo; un nombre ya tomado en la "
                   "partida no vuelve a salir.",
                   "A list of its own because the community has {min} or more names in this group; a name already "
                   "taken in the game does not come up again."),
    "source": tr("Fuente: Wikidata (CC0), consultado el {date}.", "Source: Wikidata (CC0), retrieved {date}."),
}


# --- the lists, as pipeline/play.py writes them ------------------------------------------------------------------------


def lists(s: dict) -> dict[str, dict[str | None, list[str]]]:
    """group → {None: Spain's names (all of the group), code: a community's own names}, in the lens order."""
    out = {g.unciv: defaultdict(list) for g in GROUPS}
    for name, group, code, _ in s["people"]:
        out[group][None].append(name)
        if code is not None:
            out[group][code].append(name)
    return out


def group_name(s: dict, group: str, nation: str, lang: str) -> str:
    return pick(s["texts"]["list_of"], lang).format(plural=pick(BY_NAME[group].plural, lang), nation=nation)


def pedia(s: dict, group: str, n: int, nation: str | None) -> list[Text]:
    """The Civilopedia lines of a list (Spain's when `nation` is None): how many and which, the rule, the source."""
    t, g = s["texts"], BY_NAME[group]
    lines = [Text(**{lang: pick(t["spain" if nation is None else "community"], lang).format(
        n=str(n), kinds=pick(g.kinds, lang), nation=nation) for lang in LANGS}),
             Text(**{lang: pick(t["rule"], lang).format(sitelinks=str(MIN_SITELINKS)) for lang in LANGS})]
    if group == PROPHET:
        lines.append(t["prophet"])
    lines.append(Text(**{lang: pick(t["spain_rule" if nation is None else "own_rule"], lang).format(min=str(MIN_NAMES))
                         for lang in LANGS}))
    lines.append(Text(**{lang: pick(t["source"], lang).format(date=s["vintage"]) for lang in LANGS}))
    return lines


def unit_name_groups(summary: dict) -> list[tuple[dict, list[Text], Text | None]]:
    """(group json without its Civilopedia, the Civilopedia lines, the translatable group name or None) of every group
    of the mod: Spain's six, then each community's own lists."""
    s = summary["great_people"]
    names = {n["code"]: n["name"] for n in summary["nations"]}
    out = []
    for group, by in lists(s).items():
        own = [code for code in by if code is not None]
        out.append(({"name": group, "unitNames": by[None],
                     "uniques": [f"Unavailable {ev.civ_filter(names[code])}" for code in own]},
                    pedia(s, group, len(by[None]), None), None))
        for code in own:
            label = Text(**{lang: group_name(s, group, names[code], lang) for lang in LANGS})
            out.append(({"name": label["en"], "unitNames": by[code],
                         "uniques": [f"{group} {HIDDEN}", f"Only available {ev.civ_filter(names[code])}"]},
                        pedia(s, group, len(by[code]), names[code]), label))
    return out


def unit_name_groups_json(summary: dict) -> list[dict]:
    """jsons/UnitNameGroups.json."""
    return [g | {"civilopediaText": [{"text": pick(line, "en")} for line in lines]}
            for g, lines, _ in unit_name_groups(summary)]


# --- the feature, as pipeline/play.py's MOD_FEATURES reads it ------------------------------------------------------------


def json_files(summary: dict) -> list[tuple[str, list[dict]]]:
    return [("jsons/UnitNameGroups.json", unit_name_groups_json(summary))]


def translations(summary: dict, lang: str) -> list[tuple[str, str]]:
    """The Spanish of the community lists' names and of every list's Civilopedia (Spain's lists keep Unciv's names)."""
    return [(pick(t, "en"), pick(t, lang)) for _, lines, label in unit_name_groups(summary)
            for t in ((label,) if label else ()) + tuple(lines)]


def page_fields(summary: dict, lang: str) -> dict:
    """The numbers of the page and the README in `lang`, and the table of births by community and group (`gp_rows`):
    a list of its own marked with an asterisk, Spain's total last."""
    s = summary["great_people"]
    total = Counter(group for _, group, _, _ in s["people"])
    own = {(code, group) for _, group, code, _ in s["people"] if code is not None}
    rows = [[n["name"], *(num(s["counts"].get(n["code"], {}).get(g.unciv, 0), None, lang)
                          + ("*" if (n["code"], g.unciv) in own else "") for g in GROUPS)]
            for n in summary["nations"]]
    rows.append([pick(tr("España", "Spain"), lang), *(num(total[g.unciv], None, lang) for g in GROUPS)])
    lo = s["left_out"]
    return {"gp_date": s["vintage"], "gp_min": MIN_NAMES, "gp_names": num(len(s["people"]), None, lang),
            "gp_own": len(own), "gp_alive": num(lo["alive"], None, lang), "gp_sitelinks": MIN_SITELINKS,
            "gp_few": num(lo["few_sitelinks"], None, lang),
            "gp_other": lo["other_categories"], "gp_not_canonized": lo["not_canonized"], "gp_same": lo["same_name"],
            "gp_several": s["spain_only"]["several"], "gp_none": s["spain_only"]["none"],
            "gp_rows": rows}


def check(web_dir) -> list[tuple[str, str]]:
    """unciv.json's great people: the counts add up to the rows, a row goes to a community's list only when that list
    has MIN_NAMES names and Wikidata puts every birthplace of the person in that community (the interim), no name twice
    and none Unciv would rewrite. Nothing without an Unciv map."""
    doc = read_web(Path(web_dir), "unciv.json", LANGS, optional=True)
    if doc is None:
        return []
    s = doc["summary"].get("great_people")
    if not s:
        return [("FAIL", "unciv.json: no summary.great_people")]
    people, fails = s["people"], []
    names = Counter(name for name, *_ in people)
    if any(k > 1 for k in names.values()) or any(UNCIV_SYNTAX.search(n) for n in names):
        fails.append("a name twice or with a digit or a bracket")
    if sum(n for c in s["counts"].values() for n in c.values()) + sum(s["spain_only"].values()) != len(people):
        fails.append("the counts do not add up to the names")
    own = Counter((code, group) for _, group, code, _ in people if code is not None)
    majors = {n["code"] for n in doc["summary"]["nations"] if not n["city_state"]}
    if any(code not in majors or k != s["counts"][code][group] or k < MIN_NAMES for (code, group), k in own.items()):
        fails.append("a list of a community is not a major nation's, not all its births or under the minimum")
    if any(k >= MIN_NAMES and (code, group) not in own for code, c in s["counts"].items() if code in majors
           for group, k in c.items()):
        fails.append("a community with enough names has no list of its own")
    by_qid = {p["qid"]: p for p in load_interim("wikidata_personajes")["people"]}
    astray = [name for name, _, code, q in people
              if code is not None and (q not in by_qid or birth_community(by_qid[q])[0] != code)]
    if astray:
        fails.append(f"in a community's list with a birthplace elsewhere: {', '.join(astray[:5])}")
    if fails:
        return [("FAIL", f"unciv.json great people: {'; '.join(fails)}")]
    by = Counter(group for _, group, _, _ in people)
    return [("PASS", f"unciv.json great people ({s['vintage']}): {len(people)} names, "
                     f"{', '.join(f'{g} {by[g]}' for g in BY_NAME)}; {len(own)} lists of a community; Spain's list "
                     f"only {s['spain_only']}; left out {s['left_out']}")]

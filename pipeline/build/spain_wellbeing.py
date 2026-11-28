"""Spain's wellbeing lenses, from INE's Encuesta de Condiciones de Vida (sources/es/ecv_bienestar.py; DECISIONS E121).

Two lenses in the group "government": the share of residents aged 16 and over who rate their life satisfaction
(`life_satisfaction`) and their trust in most people (`social_trust`) 7 to 10 out of 10. The survey samples each
autonomous community on its own and speaks for nothing smaller, so a hex takes its community's figure (hex → province →
community) and the map follows community borders. The figure is INE's published one; the microdata give its sample
and a 95 % margin (Z standard errors, households as clusters, a lower bound: ecv_bienestar.estimate).

Our conventions, said on the map:
* a community is coloured only with a margin of MAX_MARGIN or less (the 17 communities; Ceuta and Melilla, with some
  450 people each, stay blank and keep their figure in the tooltip);
* it is above or below Spain when the gap exceeds Z × √(se_c² + se_ES²), both from the microdata (`compare`); below
  that the tooltip says there is no clear difference.

The builder is spain.py, which calls `lenses()`; SOURCES go into its REQUIRES.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.lang import Num, Text, and_list, tr
from ..core.store import load_interim
from ..countries import active
from ..sources.es.ecv_bienestar import CUT, Z
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES, COMMUNITY_OF
from .lenses import AMENITIES_RAMP
from .spain_daily import share_text

SOURCES = ["ine_ecv_bienestar"]
SOURCE = SOURCES[0]
GROUP = "government"
GOVERNMENT_GROUP = {"id": GROUP, "name": tr("Gobierno", "Government")}
MAX_MARGIN = 0.05  # a community is coloured only with a 95 % margin of 5 points or less (our convention)
ABOVE, BELOW, SAME = "above", "below", "same"

LENSES = {
    "life_satisfaction": {
        "name": tr("Satisfacción con la vida", "Life satisfaction"), "icon": "l-life-satisfaction", "emoji": "🙂",
        "unit": tr("de 16 años o más que puntúan su vida de 7 a 10", "aged 16+ who rate their life 7 to 10"),
        "question": tr("«¿Cuál es su grado de satisfacción global con su vida en la actualidad?»",
                       "how satisfied they are with their life overall these days"),
    },
    "social_trust": {
        "name": tr("Confianza en los demás", "Trust in others"), "icon": "l-social-trust", "emoji": "🤝",
        "unit": tr("de 16 años o más que puntúan de 7 a 10 su confianza en la mayoría de la gente",
                   "aged 16+ who rate their trust in most people 7 to 10"),
        "question": tr("cuánto confía en la mayoría de la gente", "how much they trust most people"),
    },
}

NOTE = tr("Encuesta: los márgenes son al 95 % y cuentan los hogares, no las secciones censales de la muestra, así que el "
          "margen real es algo mayor. Dos comunidades solo se distinguen si su diferencia supera sus márgenes.",
          "A survey: the margins are at 95% and count households, not the census sections of the sample, so the real "
          "margin is somewhat larger. Two communities differ only if the gap exceeds their margins.")
NULL_LABEL = tr("Muestra demasiado pequeña", "Sample too small")
VERDICT = {
    ABOVE: tr("por encima de España ({spain})", "above Spain ({spain})"),
    BELOW: tr("por debajo de España ({spain})", "below Spain ({spain})"),
    SAME: tr("sin diferencia clara con España ({spain})", "no clear difference from Spain ({spain})"),
}


def compare(c: dict, nation: dict) -> str:
    """ABOVE or BELOW when a community's microdata share differs from Spain's by more than Z × √(se_c² + se_ES²),
    else SAME."""
    gap = c["micro_share"] - nation["micro_share"]
    if abs(gap) <= Z * math.hypot(c["se"], nation["se"]):
        return SAME
    return ABOVE if gap > 0 else BELOW


def coloured(c: dict) -> bool:
    return c["margin"] <= MAX_MARGIN


def points(x: float) -> Num:
    """A share in percentage points with one decimal, as each language writes it (0.033 → "3,3" / "3.3")."""
    return Num(x * 100, 1)


def line(code: str, c: dict, nation: dict) -> Text:
    """A community in the tooltip: its figure and margin, its sample, how it compares with Spain and its series, or,
    when it is not coloured, why."""
    name, share, margin = COMMUNITY_NAMES[code], share_text(c["share"], 1), points(c["margin"])
    if not coloured(c):
        return tr("{name}: {share} ± {margin} ({n} personas): muestra demasiado pequeña para colorear",
                  "{name}: {share} ± {margin} ({n} people): sample too small to colour").format(
            name=name, share=share, margin=margin, n=c["n"])
    years = sorted(c["series"])
    series = " · ".join(f"{{y{k}}}" for k in range(len(years)))
    return tr("{name}: {share} ± {margin} · {n} personas en {households} hogares · {verdict} · {first}–{last}: " + series,
              "{name}: {share} ± {margin} · {n} people in {households} households · {verdict} · {first}–{last}: "
              + series).format(
        name=name, share=share, margin=margin, n=c["n"], households=c["households"],
        verdict=VERDICT[compare(c, nation)].format(spain=share_text(nation["share"], 1)), first=years[0],
        last=years[-1], **{f"y{k}": points(c["series"][y]) for k, y in enumerate(years)})


def description(key: str, m: dict, year: int) -> Text:
    comms = m["communities"]
    shown = [c for c in comms.values() if coloured(c)]
    blank = [COMMUNITY_NAMES[k] for k, c in comms.items() if not coloured(c)]
    out = tr(
        "Proporción de residentes de 16 años o más que responden de {cut} a 10, en una escala de 0 a 10, a {question} (Encuesta de Condiciones "
        "de Vida del INE, {year}, tabla {table}; España, {spain}). El INE diseña una muestra independiente para cada "
        "comunidad autónoma y la encuesta no llega más abajo, así que cada hexágono lleva la cifra de su comunidad. "
        "Las comunidades coloreadas tienen de {n_lo} a {n_hi} encuestados y un margen al 95 % de {m_lo} a {m_hi} "
        "puntos, calculado por nosotros con los microdatos (1,96 errores típicos, con los hogares como conglomerados). "
        "Una comunidad está por encima o por debajo de España cuando la diferencia supera 1,96 × √(ec² + eE²), los "
        "errores típicos de la comunidad y de España. Solo se colorea con un margen de {max} puntos o menos, una "
        "convención nuestra{blank}. Los cambios entre años menores "
        "que el margen son ruido.",
        "Share of residents aged 16 and over who answer {cut} to 10, on a scale of 0 to 10, to {question} (INE Living Conditions Survey, "
        "{year}, table {table}; Spain: {spain}). INE draws a separate sample for each autonomous community and the "
        "survey goes no lower, so every hex carries its community's figure. The coloured communities have {n_lo} to "
        "{n_hi} respondents and a 95% margin of {m_lo} to {m_hi} points, worked out by us from the microdata (1.96 "
        "standard errors, households as clusters). A community is above or below Spain when the gap exceeds "
        "1.96 × √(sc² + sE²), the standard errors of the community and of Spain. It is coloured only with a margin "
        "of {max} points or less, our convention{blank}. Changes "
        "between years smaller than the margin are noise.")
    return out.format(cut=CUT, question=LENSES[key]["question"], year=str(year), table=str(m["table"]),
                      spain=share_text(m["nation"]["share"], 1), n_lo=min(c["n"] for c in shown),
                      n_hi=max(c["n"] for c in shown), m_lo=points(min(c["margin"] for c in shown)),
                      m_hi=points(max(c["margin"] for c in shown)), max=Num(MAX_MARGIN * 100, 0),
                      blank=tr(": {names} quedan en blanco y su cifra sale en el recuadro",
                               ": {names} stay blank and their figure is in the tooltip").format(names=and_list(blank))
                      if blank else "")


def cell_communities(world: dict) -> list[str | None]:
    """The community code of each hex (owner → province → community), None off Spanish land. `world["states"]` lists
    the provinces' codes, or {fips} as world.json writes them."""
    provs = [s["fips"] if isinstance(s, dict) else s for s in world["states"]]
    return [COMMUNITY_OF[provs[o]] if o >= 0 else None for o in world["owner"]]


def lens(key: str, data: dict, world: dict) -> dict:
    m = data["measures"][key]
    comms, nation = m["communities"], m["nation"]
    codes = list(COMMUNITIES)
    index = {c: i for i, c in enumerate(codes)}
    of_cell = cell_communities(world)
    meta = LENSES[key]
    return {
        "id": key, "group": GROUP, "name": meta["name"], "icon": meta["icon"], "emoji": meta["emoji"],
        "unit": meta["unit"], "format": "pct", "decimals": 1, "scale": "linear", "higher_is": "good",
        "ramp": AMENITIES_RAMP, "source": SOURCE, "national": nation["share"], "touch_details": True,
        "note": NOTE, "null_label": NULL_LABEL, "description": description(key, m, data["year"]),
        "values": [comms[c]["share"] if c and coloured(comms[c]) else None for c in of_cell],
        "names": [line(c, comms[c], nation) for c in codes],
        "labels": [[index[c]] if c else None for c in of_cell],
        # What check() needs from the survey, so it reads the map's own file.
        "survey": {"year": data["year"], "latest_published": data["latest_published"],
                   "communities": {c: {"share": comms[c]["share"], "margin": comms[c]["margin"],
                                       "compare": compare(comms[c], nation)} for c in codes}},
    }


def lenses(world: dict, data: dict | None = None) -> list[dict]:
    """The two lenses of the group, life satisfaction first. `data` is the interim of SOURCE (loaded when omitted)."""
    data = load_interim(SOURCE) if data is None else data
    return [lens(key, data, world) for key in LENSES]


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has both lenses; every hex carries its community's figure, or null where the community is not
    coloured; no coloured community has a margin over MAX_MARGIN. A NOTE when INE has published a newer year than the
    one the map shows. Nothing to check on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    if not (web / "lenses.json").exists():
        return [("NOTE", "wellbeing lenses: no lenses.json yet")]
    by_id = {l["id"]: l for l in json.loads((web / "lenses.json").read_text())["lenses"]}
    of_cell = cell_communities(json.loads((web / "world.json").read_text()))
    out, bad = [], []
    for key in LENSES:
        lens_ = by_id.get(key)
        if lens_ is None:
            bad.append(f"lens {key} missing")
            continue
        survey = lens_["survey"]
        comms = survey["communities"]
        shown = {c for v, c in zip(lens_["values"], of_cell) if c and v is not None}
        wide = sorted(c for c in shown if comms[c]["margin"] > MAX_MARGIN)
        if wide:
            bad.append(f"{key}: communities {wide} coloured with a margin over {MAX_MARGIN}")
        off = [i for i, (v, c) in enumerate(zip(lens_["values"], of_cell))
               if v != (comms[c]["share"] if c and coloured(comms[c]) else None)]
        if off:
            bad.append(f"{key}: {len(off)} hexes whose value is not their community's ({off[:5]})")
        if survey["latest_published"] > survey["year"]:
            out.append(("NOTE", f"{key}: INE has published {survey['latest_published']}; the map shows "
                                f"{survey['year']} (ecv_bienestar.YEAR)"))
    if bad:
        return out + [("FAIL", f"wellbeing lenses: {m}") for m in bad]
    return out + [("PASS", "wellbeing lenses: " + ", ".join(
        f"{k} {sum(coloured(v) for v in by_id[k]['survey']['communities'].values())} communities coloured"
        for k in LENSES))]

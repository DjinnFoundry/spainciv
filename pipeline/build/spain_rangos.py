"""rangos.json: the ranks of a city in «Tres ciudades» (web/js/ext/game/rango.js; DECISIONS A346-A348, E656-E658,
F282), from art. 26.1 of Ley 7/1985 de Bases del Régimen Local (boe_lrbrl).

The article's paragraphs a) to d) give four ranks: a) every municipality (aldea), b) more than 5,000 inhabitants
(villa), c) more than 20,000 (ciudad), d) more than 50,000 (urbe). The cuts come from the law's text, never from this
file. Each rank opens the services its paragraph lists: SERVICES holds the law's phrases verbatim, each with a short
name for the game, and `services` fails when a paragraph's text has anything left once its intro, its phrases and the
separators are taken out. A new wording of the law then stops the build instead of passing silently.

The rank is a game rule (E657): a city's territory counts as one municipality, and its residents are the Padrón's
(partida.json, habitantes.json), those of its hexes and not those of the municipality that names it. The rank scores
nothing; the residents already score (A348).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.lang import overlay_name, tr
from ..core.store import load_interim_payload, write_web
from ..sources.es.boe_lrbrl import LAW_ID, LETTERS, PAGE
from .texts_es import vintage

SOURCE = "boe_lrbrl"
SOURCES = [SOURCE]
REQUIRES = SOURCES
FILE = "rangos.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)
VERSION = 1
ARTICLE = "26.1"

# One rank per paragraph of art. 26.1, in its order.
RANKS = [("aldea", tr("aldea", "village")), ("villa", tr("villa", "town")), ("ciudad", tr("ciudad", "city")),
         ("urbe", tr("urbe", "large city"))]

# Each paragraph's services: the law's phrase, verbatim, and the name the game gives it. Most names keep the law's
# words; a long phrase gets a short name that says the same service. The English names carry an article where the
# service is countable, since the log runs them into a sentence.
SERVICES = {
    "a": [("alumbrado público", tr("alumbrado público", "street lighting")),
          ("cementerio", tr("cementerio", "a cemetery")),
          ("recogida de residuos", tr("recogida de residuos", "waste collection")),
          ("limpieza viaria", tr("limpieza viaria", "street cleaning")),
          ("abastecimiento domiciliario de agua potable", tr("agua potable a domicilio", "drinking water to homes")),
          ("alcantarillado", tr("alcantarillado", "sewers")),
          ("acceso a los núcleos de población", tr("acceso a los núcleos de población", "access roads to settlements")),
          ("pavimentación de las vías públicas", tr("pavimentación de las vías públicas", "paved public roads"))],
    "b": [("parque público", tr("parque público", "a public park")),
          ("biblioteca pública", tr("biblioteca pública", "a public library")),
          ("tratamiento de residuos", tr("tratamiento de residuos", "waste treatment"))],
    "c": [("protección civil", tr("protección civil", "civil protection")),
          ("evaluación e información de situaciones de necesidad social y la atención inmediata a personas en situación "
           "o riesgo de exclusión social", tr("evaluación y atención social", "social needs assessment and care")),
          ("prevención y extinción de incendios", tr("bomberos", "a fire service")),
          ("instalaciones deportivas de uso público", tr("instalaciones deportivas", "public sports facilities"))],
    "d": [("transporte colectivo urbano de viajeros", tr("transporte urbano", "urban public transport")),
          ("medio ambiente urbano", tr("medio ambiente urbano", "care of the urban environment"))],
}

# A paragraph's intro, before its list: «a) En todos los Municipios:», «b) En los Municipios con población superior a
# 5.000 habitantes, además:».
INTRO = re.compile(r"[a-d]\) En (?:todos los Municipios|los Municipios con población superior a [\d.]+ habitantes, "
                   r"además):")
SEPARATORS = re.compile(r",|\by\b|\be\b|\.")


def services(letter: str, text: str) -> list[dict]:
    """The services of paragraph `letter` as rangos.json lists them. ValueError when its intro is not the expected one,
    a phrase of SERVICES is missing from it, or something is left once the intro, the phrases and the separators are
    taken out."""
    intro = INTRO.match(text)
    if not intro:
        raise ValueError(f"26.1 {letter}): unexpected intro in {text!r}")
    rest = text[intro.end():]
    for legal, _ in sorted(SERVICES[letter], key=lambda s: -len(s[0])):
        if legal not in rest:
            raise ValueError(f"26.1 {letter}): no longer lists «{legal}»")
        rest = rest.replace(legal, " ", 1)
    left = SEPARATORS.sub(" ", rest).strip()
    if left:
        raise ValueError(f"26.1 {letter}): the law lists something SERVICES lacks: «{left}»")
    return [{"legal": legal, "name": name} for legal, name in SERVICES[letter]]


def doc(payload: dict) -> dict:
    """rangos.json from the boe_lrbrl interim."""
    law = payload["data"]
    paragraphs = law["paragraphs"]
    if [p["letter"] for p in paragraphs] != list(LETTERS):
        raise ValueError(f"{SOURCE}: art. 26.1 should have paragraphs a) to d)")
    ranks = [{"id": rid, "name": name, "over": p["over"] or 0, "paragraph": p["letter"], "law_text": p["text"],
              "services": services(p["letter"], p["text"])} for (rid, name), p in zip(RANKS, paragraphs)]
    cuts = {r["id"]: r["over"] for r in ranks[1:]}
    names = {r["id"]: r["name"] for r in ranks}
    return {
        "version": VERSION, "source": SOURCE,
        "law": {"id": LAW_ID, "article": ARTICLE, "url": PAGE, "consolidated": law["version"]["id_norma"],
                "wording": {"id": law["wording"]["id_norma"], "law": law["wording"]["law"],
                            "in_force": law["wording"]["in_force"]}},
        "vintage": vintage(payload.get("vintage")),
        "ranks": ranks,
        "notes": {
            "rule": tr("Una ciudad tiene rango de {aldea}, {villa}, {ciudad} o {urbe} según los vecinos de su territorio "
                       "ese año, con los cortes del artículo 26.1 de la Ley 7/1985 de Bases del Régimen Local: más de "
                       "{villa_n}, {ciudad_n} y {urbe_n} habitantes. Cada rango suma los servicios que ese artículo "
                       "exige a un municipio de ese tamaño. El rango no da puntos, porque los vecinos ya puntúan.",
                       "A city has {aldea}, {villa}, {ciudad} or {urbe} rank by the residents of its territory that "
                       "year, with the cuts of article 26.1 of Spain's Ley 7/1985 on local government: more than "
                       "{villa_n}, {ciudad_n} and {urbe_n} inhabitants. Each rank adds the services that article "
                       "requires of a municipality that size. The rank scores no points, since the residents already "
                       "score.").format(**names, **{f"{k}_n": v for k, v in cuts.items()}),
            "titles": tr("Aquí el territorio cuenta como un solo municipio, aunque reúna varios, y su rango sale de los "
                         "vecinos de sus hexágonos, no de los del municipio que da nombre a la ciudad. Puede quedarse "
                         "corto: una ciudad llamada Cuenca puede nacer {villa} aunque el municipio de Cuenca pase de "
                         "{urbe_n} vecinos en el Padrón. O ir mucho más allá: una llamada Gelsa, un pueblo de unos mil "
                         "vecinos, llega a {urbe} si crece hasta los barrios de Zaragoza. {aldea}, {villa}, {ciudad} y "
                         "{urbe} nombran tramos de población; los títulos históricos de villa o de ciudad que tienen "
                         "algunos pueblos no cuentan.",
                         "Here the territory counts as one municipality, even when it spans several, and its rank comes "
                         "from the residents of its hexes, not from those of the municipality that names the city. It "
                         "can fall short: a city named Cuenca can start at {villa} rank although the municipality of "
                         "Cuenca has more than {urbe_n} residents in the Padrón. Or go far beyond: one named Gelsa, a "
                         "village of about a thousand residents, reaches {urbe} rank if it grows into the suburbs of "
                         "Zaragoza. {aldea}, {villa}, {ciudad} and {urbe} name population bands; the historic titles of "
                         "villa or ciudad that some Spanish towns hold do not count.").format(
                **{k: v.map(lambda s, _: s[0].upper() + s[1:]) if k == "aldea" else v for k, v in names.items()},
                urbe_n=cuts["urbe"]),
        },
    }


def problems(doc_: dict) -> list[str]:
    """What is wrong with rangos.json. Its English overlay holds only texts, which tests/test_i18n.py checks for every
    data file."""
    out = []
    ranks = doc_.get("ranks", [])
    if [r.get("paragraph") for r in ranks] != list(LETTERS):
        out.append(f"ranks should be the paragraphs a to d in order, got {[r.get('paragraph') for r in ranks]}")
    overs = [r.get("over") for r in ranks]
    if not overs or overs[0] != 0 or any(type(o) is not int for o in overs) \
            or any(b <= a for a, b in zip(overs, overs[1:])):
        out.append(f"cuts should be 0 then strictly ascending whole numbers, got {overs}")
    for r in ranks:
        if not r.get("services"):
            out.append(f"{r.get('id')}: no services")
        for s in r.get("services", []):
            if s.get("legal") not in r.get("law_text", ""):
                out.append(f"{r.get('id')}: «{s.get('legal')}» is not in its paragraph")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / FILE
    if not path.exists():
        return [("NOTE", f"{FILE}: not built")] if (web / "partida.json").exists() else []
    base = json.loads(path.read_text())
    over = web / overlay_name(FILE, "en")
    if not over.exists():
        return [("FAIL", f"{FILE}: {over.name} missing")]
    bad = problems(base)
    if bad:
        return [("FAIL", f"{FILE}: {m}") for m in bad]
    return [("PASS", f"{FILE}: {len(base['ranks'])} ranks, cuts "
                     f"{', '.join(str(r['over']) for r in base['ranks'][1:])} (wording of {base['law']['wording']['law']})")]


def build() -> None:
    out = doc(load_interim_payload(SOURCE))
    print("    ranks: " + ", ".join(f"{r['id']} > {r['over']} ({len(r['services'])} services)" for r in out["ranks"]))
    write_web(FILE, out)

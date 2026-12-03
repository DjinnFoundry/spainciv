"""vecinos.json: ten real, anonymous residents of each urban area from INE's 10 % sample of the 2021 census, for the
City View's Citizens section in Spain (web/js/ext/cityView/vecinos.js; DECISIONS A168, A169, E449-E452).

* **Who** (E449): for each urban area of cities.json, its member municipalities that INE identifies in the sample
  (over 10,000 residents). sources/es/ine_censo_microdatos.py keeps up to PER_CITY people of each, from different
  households, in an order drawn with the municipality's code as seed and stratified so the mix of sex, children,
  workers, unemployed people, pensioners and students by age is the municipality's sample's. draw() takes PER_CITY of
  the members' kept people stratified the same way over the area (the members' `strata` added up), each place going
  to a member with probability proportional to its sample in that group, with the area's id as seed: the thirty
  follow the area's mix and where its residents live, and a rebuild of the same file gives the same people. spread()
  deals them into SETS sets of SHOWN so each set has a third of each sex and group and as few repeated cards as the
  thirty allow; an area whose members hold fewer than PER_CITY keeps its whole sets. An area with no identified
  member gets null.
* **What a card says** (E450, E451): whole sentences, written here in both languages, the browser only joins them.
  The first gives sex, a five-year age band and birth as province, region or continent; then education in five groups, activity, the
  occupation paraphrased from INE's CNO-11 two-digit label and whether the person works for themselves or for
  others, and the household from the person's own record, its numbers in words (only its kind for a worker, in
  sentences that never match an exact one). No names, no municipality, no exact age, no country.
* **Figures** (an art convention): workers whose occupation has a figure take that `workforce` figure (FIGURES),
  everyone else the `age` figure of their band (age_figure); `sex` picks long or short hair. Both rows are drawn by
  web/js/ext/cityView/figures.js.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from pathlib import Path

from ..core.lang import Text, tr
from ..core.paths import ROOT
from ..core.store import interim_dir, load_interim, load_interim_payload, load_web, read_web, write_web
from ..core.store import web_dir as store_web_dir
from ..countries import active
from ..sources.es.ine_censo_microdatos import (AGE_BAND, K, MIN_MUNICIPALITY, PER_MUNICIPALITY, TOP_BAND, WOMEN,
                                              YEAR, band_years, stratum)
from .texts_es import vintage

SOURCE = "ine_censo2021_microdatos"
REQUIRES = [SOURCE, "cities.json"]
FILE = "vecinos.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
SHOWN, SETS = 10, 3
PER_CITY = SHOWN * SETS
assert PER_CITY <= PER_MUNICIPALITY
SAMPLE_SHARE = (0.09, 0.11)  # check(): a province's sample ÷ its 2021 population outside this is a warning
FIGURES_JS = ROOT / "web" / "js" / "ext" / "cityView" / "figures.js"
PARTS = ("who", "study", "work", "home")

# --- the figures (an art convention) -------------------------------------------------------------------------------
# Occupations with a figure that fits them; the rest (care outside health, personal services, security, domestic
# service, cleaning, street and waste jobs) take the figure of their age rather than one that would say another trade.
_FIGURE_GROUPS = {
    "executive": ("11", "12", "13", "14", "15"),
    "healer": ("21", "33", "56"),
    "engineer": ("24", "27", "31", "38"),
    "scholar": ("22", "23", "25", "26", "28", "29", "37"),
    "clerk": ("34", "35", "36", "41", "42", "43", "44", "45", "52", "53", "54", "55"),
    "service": ("50", "51", "93"),  # the figure is a cook
    "farmer": ("61", "62", "63", "64", "95"),
    "builder": ("32", "71", "72", "96"),
    "maker": ("73", "74", "75", "76", "77", "78", "81", "82", "83", "84", "97", "98"),
}
FIGURES = {code: fig for fig, codes in _FIGURE_GROUPS.items() for code in codes}


def age_figure(band: int) -> str:
    """The `age` figure of a band: under 16 child, 16-34 young, 35-64 midlife, 65 and over elder."""
    years = band_years(band)[0]
    return "child" if years < 15 else "young" if years < 35 else "midlife" if years < 65 else "elder"


# --- the sentences -------------------------------------------------------------------------------------------------
WORDS = {"es": {1: "un", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco"},
         "en": {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}}

# Where a person was born, as the second half of the card's first sentence (who_text).
BIRTH = {
    "prov": tr("{born} en esta provincia", "born in this province"),
    "ccaa": tr("{born} en otra provincia de esta comunidad", "born in another province of this region"),
    "esp": tr("{born} en otra comunidad autónoma", "born in another region of Spain"),
    "former": tr("{born} en un antiguo territorio español", "born in a former Spanish territory"),
    "eu": tr("{born} en otro país de Europa", "born elsewhere in Europe"),
    "af": tr("{born} en África", "born in Africa"),
    "am": tr("{born} en América", "born in the Americas"),
    "as": tr("{born} en Asia", "born in Asia"),
    "oc": tr("{born} en Oceanía", "born in Oceania"),
}
STUDY = [  # the five groups of sources/es/ine_censo_microdatos.STUDY: the highest level finished (ESREAL_CNEDA)
    tr("Terminó la primaria o no llegó a terminarla.", "Finished primary school or less."),
    tr("Terminó la ESO o su equivalente.", "Finished lower secondary school."),
    tr("Terminó el bachillerato o una FP de grado medio.", "Finished upper secondary school or intermediate vocational training."),
    tr("Terminó una FP de grado superior o su equivalente.", "Finished higher vocational training."),
    tr("Tiene estudios universitarios.", "Has a university degree."),
]
ACTIVITY = {
    "paro": tr("Está en paro.", "{She} is unemployed."),
    "pens": tr("Cobra una pensión.", "{She} draws a pension."),
    "est": tr("Estudia.", "{She} is a student."),
    "inac": tr("No tiene empleo ni lo busca.", "{She} is neither working nor looking for work."),
}
# T_SITU in two (sources/es/ine_censo_microdatos.SITUATIONS); INE's «Otra situación» says nothing.
SITUATION = {
    "own": tr("Trabaja por su cuenta.", "{She} is self-employed."),
    "others": tr("Es {employee}.", "{She} is an employee."),
}
# INE's CNO-11 two-digit groups (T_CNO), paraphrased in plain words; gender-neutral in Spanish.
OCCUPATION = {
    "11": tr("Dirige un organismo público, una gran organización o una empresa.", "Runs a public body, a large organisation or a company."),
    "12": tr("Dirige un departamento de administración o de ventas.", "Heads an administration or sales department."),
    "13": tr("Dirige la producción o las operaciones de una empresa.", "Heads production or operations at a company."),
    "14": tr("Dirige un hotel, un restaurante o un comercio.", "Runs a hotel, a restaurant or a shop."),
    "15": tr("Dirige otra empresa de servicios.", "Runs another kind of service business."),
    "21": tr("Trabaja en la sanidad, como profesional de la salud.", "Works in health care as a health professional."),
    "22": tr("Da clase, de la escuela infantil a la enseñanza postsecundaria.", "Teaches, anywhere from nursery school to post-secondary."),
    "23": tr("Se dedica a otro tipo de enseñanza.", "Works in another kind of teaching."),
    "24": tr("Trabaja en ciencias, matemáticas o ingeniería.", "Works in science, mathematics or engineering."),
    "25": tr("Trabaja en el derecho.", "Works in law."),
    "26": tr("Trabaja como especialista en organización, gestión o ventas.", "Works as a specialist in organisation, management or marketing."),
    "27": tr("Trabaja en informática, en tecnologías de la información.", "Works in information technology."),
    "28": tr("Trabaja en las ciencias sociales.", "Works in the social sciences."),
    "29": tr("Trabaja en la cultura o el espectáculo.", "Works in culture or entertainment."),
    "31": tr("Tiene un puesto técnico en ciencias o ingeniería.", "Works as a science or engineering technician."),
    "32": tr("Supervisa trabajos en minas, fábricas u obras.", "Supervises work in mines, factories or construction."),
    "33": tr("Trabaja en la sanidad, en un puesto técnico o en terapias alternativas.", "Works in health care as a technician or in alternative therapies."),
    "34": tr("Da apoyo en finanzas o matemáticas.", "Works in a support role in finance or mathematics."),
    "35": tr("Trabaja en ventas, como representante o agente comercial.", "Works in sales as a representative or agent."),
    "36": tr("Da apoyo a la gestión administrativa o a las fuerzas de seguridad.", "Works in administrative support or as a security forces technician."),
    "37": tr("Da apoyo en servicios jurídicos, sociales, culturales o deportivos.", "Works in a support role in law, social work, culture or sport."),
    "38": tr("Tiene un puesto técnico de informática o telecomunicaciones.", "Works as an IT or telecoms technician."),
    "41": tr("Trabaja en una oficina, en contabilidad, finanzas o apoyo a la producción y el transporte.", "Works in an office, in accounts, finance or production and transport support."),
    "42": tr("Trabaja en una biblioteca, en correos o en algo parecido.", "Works in a library, the post or similar."),
    "43": tr("Trabaja en una oficina, sin atender al público.", "Works in an office, away from the public."),
    "44": tr("Atiende en una agencia de viajes, una recepción, una centralita o una ventanilla.", "Deals with the public at a travel agency, a reception desk, a switchboard or a counter."),
    "45": tr("Trabaja en una oficina, atendiendo al público.", "Works in an office, dealing with the public."),
    "50": tr("Tiene un bar o un restaurante y cocina o sirve en él.", "Owns a bar or restaurant and cooks or serves there."),
    "51": tr("Trabaja en la hostelería, en la cocina o sirviendo mesas.", "Works in a kitchen or waits tables."),
    "52": tr("Despacha en una tienda o un almacén.", "Serves customers in a shop or store."),
    "53": tr("Tiene una tienda.", "Owns a shop."),
    "54": tr("Vende fuera de las tiendas.", "Sells outside shops."),
    "55": tr("Trabaja en una caja o una taquilla.", "Works at a till or a ticket office."),
    "56": tr("Cuida a personas en servicios de salud.", "Cares for people in health services."),
    "57": tr("Cuida a personas fuera de la sanidad.", "Cares for people outside health services."),
    "58": tr("Trabaja en servicios personales.", "Works in personal services."),
    "59": tr("Trabaja en protección y seguridad.", "Works in protection and security."),
    "61": tr("Trabaja en el campo, en la agricultura.", "Works the land, growing crops."),
    "62": tr("Trabaja con ganado.", "Works with livestock."),
    "63": tr("Trabaja en el campo, con cultivos y ganado.", "Works on a mixed crop and livestock farm."),
    "64": tr("Trabaja en el monte, la pesca o la caza.", "Works in forestry, fishing or hunting."),
    "71": tr("Trabaja en la obra, en estructuras.", "Works in construction, on structures."),
    "72": tr("Trabaja en acabados de obra o instalaciones.", "Works on building finishes or installations."),
    "73": tr("Trabaja el metal: suelda, monta estructuras o hace herramientas.", "Works metal: welding, building frames or making tools."),
    "74": tr("Repara o ajusta maquinaria.", "Repairs or fits machinery."),
    "75": tr("Trabaja en electricidad y electrotecnia.", "Works in electrics and electrical engineering."),
    "76": tr("Tiene un oficio de precisión: metal, cerámica, vidrio, artesanía o artes gráficas.", "Works in a precision craft: metal, ceramics, glass, handicrafts or printing."),
    "77": tr("Trabaja en la industria de la alimentación, las bebidas o el tabaco.", "Works in food, drink or tobacco production."),
    "78": tr("Trabaja la madera, el textil, la piel o el calzado, u otro oficio.", "Works with wood, textiles, leather or shoes, or in another trade."),
    "81": tr("Maneja instalaciones o maquinaria fija.", "Operates plant or fixed machinery."),
    "82": tr("Monta piezas en una fábrica.", "Assembles parts in a factory."),
    "83": tr("Conduce trenes, maquinaria pesada o agrícola, o trabaja en un barco.", "Drives trains or heavy or farm machinery, or works on a ship."),
    "84": tr("Conduce un vehículo de transporte urbano o por carretera.", "Drives a vehicle in urban or road transport."),
    "91": tr("Trabaja en el servicio doméstico.", "Works in domestic service."),
    "92": tr("Trabaja en la limpieza.", "Works as a cleaner."),
    "93": tr("Ayuda en la preparación de comidas.", "Helps prepare food."),
    "94": tr("Recoge residuos, vende en la calle o hace otro trabajo básico de servicios.", "Collects waste, sells in the street or does another basic service job."),
    "95": tr("Trabaja de peón en el campo, el monte o la pesca.", "Works as a labourer on a farm, in forestry or fishing."),
    "96": tr("Trabaja de peón en la obra o la mina.", "Works as a labourer in construction or mining."),
    "97": tr("Trabaja de peón en una fábrica.", "Works as a factory labourer."),
    "98": tr("Trabaja de peón en el transporte, la carga o la reposición.", "Works as a labourer in transport, loading or shelf stacking."),
}

RULE = tr(
    "Son registros reales de la muestra anónima del 10 % de los hogares que publica el INE. El INE no da nombres ni "
    "direcciones y no identifica los municipios de 10.000 habitantes o menos. Aquí se enseña menos todavía: la edad "
    "en tramos de cinco años (los de 15 van con los de 10 a 14, porque a los menores de 16 el censo no les pregunta "
    "estudios ni trabajo), el país de nacimiento por continente, ningún municipio y solo personas cuya combinación "
    "de rasgos aparece en al menos tres hogares de su municipio en la muestra, para que ni hermanos ni compañeros de "
    "piso se tapen entre sí. Las combinaciones raras quedan fuera, así "
    "que estos diez tiran a lo común. Tampoco salen las personas con algún dato mostrado imputado por el INE, "
    "incluidos los lazos de pareja, padres o parientes de los que sale su hogar. Solo hogares: no salen residencias, "
    "cuarteles ni otros alojamientos colectivos.",
    "These are real records from the anonymous sample of 10 % of households that INE publishes. INE gives no names or "
    "addresses and does not identify municipalities of 10,000 residents or fewer. This page shows even less: age in "
    "five-year bands (15-year-olds go with 10 to 14, as the census asks no one under 16 about school or work), "
    "country of birth as a continent, no municipality, and only people whose combination of traits occurs in at "
    "least three households of their municipality's sample, so that siblings or flatmates never cover for each "
    "other. Rare combinations are left out, so these ten lean towards the "
    "common. People with any shown field imputed by INE are left out too, including the partner, parent or relative "
    "links their household comes from. Households only: care homes, barracks and other communal establishments are "
    "not in the sample.")


def gendered(text: Text, sex: str) -> Text:
    """A sentence with the person's grammatical gender filled in: {born} and {employee} in Spanish, {She} and {she}
    in English."""
    w = sex == WOMEN
    return Text(es=text["es"].format(born="nacida" if w else "nacido", employee="asalariada" if w else "asalariado"),
                en=text["en"].format(She="She" if w else "He", she="she" if w else "he"))


def age_text(sex: str, band: int) -> Text:
    """Who the person is, by sex and age band, without a full stop ("Mujer de entre 35 y 39 años")."""
    lo, hi = band_years(band)
    woman = sex == WOMEN
    es = ("Niña" if woman else "Niño") if lo < 15 else ("Chica" if woman else "Chico") if lo < 20 else (
        "Mujer" if woman else "Hombre")
    en = ("Girl" if woman else "Boy") if lo < 15 else ("Young woman" if woman else "Young man") if lo < 20 else (
        "Woman" if woman else "Man")
    if lo == 0:
        return tr(f"{es} de menos de cinco años", f"{en} under five")
    if hi is None:
        return tr(f"{es} de {lo} años o más", f"{en} aged {lo} or over")
    return tr(f"{es} de entre {lo} y {hi} años", f"{en} aged between {lo} and {hi}")


def who_text(sex: str, band: int, birth: str) -> Text:
    """The card's first sentence: sex, age band and where the person was born."""
    age, born = age_text(sex, band), gendered(BIRTH[birth], sex)
    return Text(es=f"{age['es']}, {born['es']}.", en=f"{age['en']}, {born['en']}.")


def work_text(act: str, cno: str, situ: str, sex: str) -> Text:
    if act != "ocu":
        return gendered(ACTIVITY[act], sex)
    if situ not in SITUATION:  # INE's «Otra situación»
        return OCCUPATION[cno]
    extra = gendered(SITUATION[situ], sex)
    return Text(es=f"{OCCUPATION[cno]['es']} {extra['es']}", en=f"{OCCUPATION[cno]['en']} {extra['en']}")


# The kinds of household of an employed person's card (sources/es/ine_censo_microdatos.coarse_home): they name the
# kind only, may leave other housemates unsaid and are worded so none reads like an exact sentence of home_text().
COARSE_HOME = {
    "pareja": tr("Vive en pareja, sin hijos.", "Lives as a couple, without children."),
    "pareja_hijos": tr("Vive en pareja, con uno o más hijos.", "Lives as a couple, with one or more children."),
    "prog": tr("Vive sin pareja, con uno o más hijos.", "Lives without a partner, with one or more children."),
    "hijo": tr("Vive con uno de sus padres o con los dos.", "Lives with one or both parents."),
    "comparte": tr("Comparte casa sin formar núcleo familiar con nadie de ella.",
                   "Shares a home without forming a family unit with anyone in it."),
}


def _n(n: int, lang: str) -> str:
    return WORDS[lang][n]


def _say(fixed: dict, n: int, other) -> str:
    """The fixed wording of `n` when there is one, else other()."""
    return fixed[n] if n in fixed else other()


def home_text(code: str, sex: str) -> Text:
    """The household sentence(s) of a household code (sources/es/ine_censo_microdatos.household) for a person of
    `sex`; the numbers in words."""
    base, _, more = code.partition("+")
    kind, *args = base.split(":")
    n = [int(a) for a in args if a.isdigit()]
    her = "her" if sex == WOMEN else "his"
    if code in COARSE_HOME:
        return COARSE_HOME[code]
    if kind == "solo":
        out = tr("Vive sola." if sex == WOMEN else "Vive solo.", "Lives alone.")
    elif kind == "pareja":
        k = n[0]
        es = _say({0: "", 1: " y un hijo o una hija", 4: " y cuatro hijos o más"}, k, lambda: f" y {_n(k, 'es')} hijos")
        en = _say({0: "", 1: " and one child", 4: " and four or more children"}, k, lambda: f" and {_n(k, 'en')} children")
        out = tr(f"Vive con su pareja{es}.", f"Lives with {her} partner{en}.")
    elif kind == "prog":
        k = n[0]
        es = _say({1: "su hijo o su hija", 4: "cuatro hijos o más"}, k, lambda: f"sus {_n(k, 'es')} hijos")
        en = _say({1: f"{her} child", 4: "four or more children"}, k, lambda: f"{her} {_n(k, 'en')} children")
        out = tr(f"Vive con {es}.", f"Lives with {en}.")
    elif kind == "hijo":
        who, s = args[0], n[0]
        es = {"ambos": "sus padres", "madre": "su madre", "padre": "su padre", "uno": "uno de sus padres"}[who]
        en = {"ambos": "both parents", "madre": f"{her} mother", "padre": f"{her} father", "uno": "one parent"}[who]
        es += _say({0: "", 1: " y un hermano o una hermana", 3: " y tres hermanos o más"}, s, lambda: f" y {_n(s, 'es')} hermanos")
        en += _say({0: "", 1: " and one brother or sister", 3: " and three or more siblings"}, s, lambda: f" and {_n(s, 'en')} siblings")
        out = tr(f"Vive con {es}.", f"Lives with {en}.")
    elif kind in ("nofam", "fam", "otros"):
        k = n[0]
        plus_es, plus_en = (" o más", " or more") if k == 4 else ("", "")
        if kind == "nofam":
            es = (f"una persona que no es de su familia" if k == 1
                  else f"{_n(k, 'es')} personas{plus_es} que no son de su familia")
            en = "one person who is not family" if k == 1 else f"{_n(k, 'en')}{plus_en} people who are not family"
            out = tr(f"Comparte casa con {es}.", f"Shares a home with {en}.")
        elif kind == "fam":
            es = "un familiar" if k == 1 else f"{_n(k, 'es')} familiares{plus_es}"
            en = "one relative" if k == 1 else f"{_n(k, 'en')}{plus_en} relatives"
            out = tr(f"Vive con {es}.", f"Lives with {en}.")
        else:
            es = "otra persona" if k == 1 else f"{_n(k, 'es')} personas{plus_es}"
            en = "one other person" if k == 1 else f"{_n(k, 'en')}{plus_en} other people"
            out = tr(f"Comparte casa con {es}.", f"Shares a home with {en}.")
    else:
        raise ValueError(f"vecinos: unknown household code {code!r}")
    if more == "5":
        out = out + tr(" En el hogar son cinco personas o más.", " The household has five people or more.")
    elif more:
        k = int(more)
        out = out + (tr(" En casa vive una persona más.", " One more person lives in the home.") if k == 1 else
                     tr(f" En casa viven {_n(k, 'es')} personas más.", f" {_n(k, 'en').capitalize()} more people live in the home."))
    return out


# --- the draw ------------------------------------------------------------------------------------------------------
def draw(city_id: str, members: list[str], munis: dict) -> list[list]:
    """PER_CITY people of an urban area, stratified like the source's draw (ine_censo_microdatos.select) over the
    whole area: place after place goes to the group (sex × children, or sex × activity × age) with the highest area
    sample ÷ (2 × places so far + 1), then, with random.Random(city_id), to a member municipality with probability
    proportional to its sample in that group, which gives its next kept person of the group. A group or municipality
    whose kept people run out leaves the draw; fewer than PER_CITY when the members hold fewer."""
    rng = random.Random(city_id)
    want: Counter = Counter()
    pools: dict[str, dict[str, list]] = {}
    for c in sorted(members):
        want.update(munis[c]["strata"])
        for rec in munis[c]["people"]:
            pools.setdefault(stratum(rec[0], rec[1], rec[4]), {}).setdefault(c, []).append(rec)
    places: Counter = Counter()
    out = []
    while len(out) < PER_CITY and pools:
        group = max(sorted(pools), key=lambda g: want[g] / (2 * places[g] + 1))
        by_muni = pools[group]
        order = sorted(by_muni)
        pick = rng.choices(order, weights=[munis[c]["strata"][group] for c in order])[0]
        out.append(by_muni[pick].pop(0))
        places[group] += 1
        if not by_muni[pick]:
            del by_muni[pick]
        if not by_muni:
            del pools[group]
    return out


def spread(people: list[list], seed: str) -> list[list]:
    """The drawn people (whole sets of SHOWN only), reordered into sets: sorted by sex, activity and then the whole
    card, so like people sit together, and dealt round the sets in turn. Each set gets a third of each sex (± 1) and
    of each activity group, and a card drawn c times shows at most ⌈c / sets⌉ times in a set. Each set is then
    shuffled with random.Random(seed), so the cards do not come grouped."""
    people = people[:len(people) // SHOWN * SHOWN]
    sets = len(people) // SHOWN
    order = sorted(range(len(people)), key=lambda i: (people[i][0], people[i][4], people[i], i))
    rng = random.Random(seed)
    out = []
    for k in range(sets):
        dealt = [people[i] for i in order[k::sets]]
        rng.shuffle(dealt)
        out += dealt
    return out


class Phrases:
    """The sentence lists of the file, each sentence once, in order of first use."""

    def __init__(self):
        self.lists = {p: [] for p in PARTS}
        self.index = {p: {} for p in PARTS}

    def __call__(self, part: str, text: Text) -> int:
        key = (text["es"], text["en"])
        if key not in self.index[part]:
            self.index[part][key] = len(self.lists[part])
            self.lists[part].append(text)
        return self.index[part][key]


def person_doc(rec: list, phrases: Phrases) -> dict:
    sex, band, birth, study, act, cno, situ, home = rec
    row, fig = ("workforce", FIGURES[cno]) if cno in FIGURES else ("age", age_figure(band))
    return {"row": row, "fig": fig, "sex": "w" if sex == WOMEN else "m", "p": [
        phrases("who", who_text(sex, band, birth)),
        phrases("study", STUDY[study]) if study >= 0 else -1,
        phrases("work", work_text(act, cno, situ, sex)) if act else -1,
        phrases("home", home_text(home, sex))]}


def build_doc(src: dict, cities: list[dict], when) -> dict:
    munis = src["municipalities"]
    phrases = Phrases()
    out = {}
    for c in sorted(cities, key=lambda c: c["id"]):
        members = [m for m in c.get("counties", []) if m in munis]
        people = spread(draw(c["id"], members, munis), c["id"])
        out[c["id"]] = None if not people else {
            "sample": sum(munis[m]["sample"] for m in members), "eligible": sum(munis[m]["eligible"] for m in members),
            "munis": len(members), "members": len(c.get("counties", [])),
            "people": [person_doc(r, phrases) for r in people]}
    return {"version": VERSION, "year": src["year"], "vintage": when, "sources": [SOURCE],
            "rule": {"k": src["k"], "min_municipality": src["min_municipality"], "age_band": AGE_BAND,
                     "top_band": TOP_BAND, "per_city": PER_CITY, "shown": SHOWN, "text": RULE},
            "phrases": phrases.lists, "cities": out}


def build() -> None:
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    old = any("strata" not in m for m in src["municipalities"].values())
    if src["k"] != K or src["per_municipality"] < PER_CITY or old:
        raise ValueError(f"{SOURCE}: interim of k={src['k']}, {src['per_municipality']} per municipality; rerun process")
    if missing := sorted(set(src["occupations"]) - set(OCCUPATION)):
        raise ValueError(f"{FILE}: CNO-11 groups without a sentence: {missing}")
    doc = build_doc(src, load_web("cities.json"), vintage(payload["vintage"]))
    shown = [c for c in doc["cities"].values() if c]
    short = sum(len(c["people"]) < PER_CITY for c in shown)
    print(f"    {len(shown)} of {len(doc['cities'])} urban areas with residents ({short} with fewer than {PER_CITY}); "
          + ", ".join(f"{len(v)} {k}" for k, v in doc["phrases"].items()) + " sentences")
    write_web(FILE, doc)


# --- check ---------------------------------------------------------------------------------------------------------
def figure_keys(text: str) -> dict[str, set[str]]:
    """The keys of the workforce and age rows of figures.js's CATEGORY_COLOR."""
    out = {}
    for row in ("workforce", "age"):
        m = re.search(rf"\b{row}:\s*\{{([^}}]*)\}}", text)
        out[row] = set(re.findall(r"(\w+):", m.group(1))) if m else set()
    return out


def problems(doc: dict, city_ids: set[str], figs: dict[str, set[str]]) -> list[str]:
    bad = []
    for key in ("version", "year", "vintage", "sources", "rule", "phrases", "cities"):
        if key not in doc:
            bad.append(f"no {key}")
    if bad:
        return bad
    rule = doc["rule"]
    if rule.get("shown") != SHOWN or rule.get("per_city") != PER_CITY or rule.get("k", 0) < K:
        bad.append(f"rule {rule.get('k')}/{rule.get('shown')}/{rule.get('per_city')}, not {K}/{SHOWN}/{PER_CITY}")
    sizes = {p: len(doc["phrases"].get(p, [])) for p in PARTS}
    for cid, c in doc["cities"].items():
        if cid not in city_ids:
            bad.append(f"{cid} is not in cities.json")
        if c is None:
            continue
        if missing := [k for k in ("sample", "eligible", "munis", "members", "people") if k not in c]:
            bad.append(f"{cid}: no {', '.join(missing)}")
            continue
        n = len(c["people"])
        if not (0 < n <= PER_CITY and n % SHOWN == 0):  # spread() keeps whole sets; fewer when the members hold fewer
            bad.append(f"{cid}: {n} people, not one to {SETS} sets of {SHOWN}")
        if not 0 < c["munis"] <= c["members"] or not len(c["people"]) <= c["eligible"] <= c["sample"]:
            bad.append(f"{cid}: {c['munis']} of {c['members']} members, {c['eligible']} of {c['sample']} eligible")
        for j, p in enumerate(c["people"]):
            if p.get("fig") not in figs.get(p.get("row"), ()):
                bad.append(f"{cid} #{j}: figure {p.get('row')}/{p.get('fig')} not in figures.js")
            idx = p.get("p", [])
            if len(idx) != len(PARTS) or any(not (-1 <= i < sizes[part]) or (i == -1 and part in ("who", "home"))
                                             for part, i in zip(PARTS, idx)):
                bad.append(f"{cid} #{j}: phrase indices {idx} out of range")
    if missing := sorted(city_ids - set(doc["cities"])):
        bad.append(f"urban areas missing: {missing[:5]}")
    return bad


def sample_shares(provinces: dict[str, int], padron: dict) -> dict[str, float]:
    """Each province's sample ÷ its residents on 1 January 2021 (INE Padrón)."""
    return {p: n / padron[p]["pop"][str(YEAR)] for p, n in provinces.items()
            if p in padron and padron[p]["pop"].get(str(YEAR))}


def check(web_dir) -> list[tuple[str, str]]:
    """The file's shape (every city of cities.json, one to three full sets, phrase indices in range, figures figures.js can
    draw); with the interims at hand, each province's sample near a tenth of its 2021 population (a warning, not a
    failure, outside SAMPLE_SHARE)."""
    web_dir = Path(web_dir)
    path, world_path = web_dir / FILE, web_dir / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else {}
    if world.get("country", {}).get("id") not in (None, "es") and not path.exists():
        return []
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the City View shows no residents)")]
    doc = read_web(web_dir, FILE)
    cities = json.loads((web_dir / "cities.json").read_text())
    bad = problems(doc, {c["id"] for c in cities}, figure_keys(FIGURES_JS.read_text(encoding="utf-8")))
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad[:10]))]
    lines = []
    own = web_dir.resolve() == store_web_dir().resolve()
    if own and all((interim_dir() / f"{n}.json").exists() for n in (SOURCE, "ine_padron")):
        shares = sample_shares(load_interim(SOURCE)["provinces"], load_interim("ine_padron")["provinces"])
        off = {p: s for p, s in shares.items() if not SAMPLE_SHARE[0] <= s <= SAMPLE_SHARE[1]}
        level = "WARN" if off else "PASS"
        lines.append((level, f"{FILE}: the sample holds {min(shares.values()):.1%}-{max(shares.values()):.1%} of each "
                             f"province's 2021 residents" + (f"; outside {SAMPLE_SHARE}: {off}" if off else "")))
    else:
        lines.append(("NOTE", f"{FILE}: interims not at hand, the sample's share of each province not checked"))
    shown = [c for c in doc["cities"].values() if c]
    nulls = len(doc["cities"]) - len(shown)
    short = sum(len(c["people"]) < PER_CITY for c in shown)
    return lines + [("PASS", f"{FILE}: {len(shown)} urban areas with sets of {SHOWN} residents, "
                             f"{len(shown) - short} with all {SETS}"
                             + (f", {nulls} with none identified" if nulls else ""))]

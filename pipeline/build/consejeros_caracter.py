"""The advisors' character (DECISIONS A216, E516-E517, F208): one trait per character of the roster, from a closed set
of ten, and the rule of the daily game's requests each trait goes with. A helper without build(); spain_consejeros.py
writes each character's `trait` into consejeros_<key>.json and its check FAILs on any `problems()`.

A trait is our reading of the character's roster entry, not data: it is shown as ours, with the words it rests on
(`evidence`), copied letter for letter from the character's `fit` or the quote the page shows, in both languages, and
`problems` checks that they are there. The rules are conventions of the game; web/js/ext/game/caracter.js applies them
(the ids in TRAITS are the same there, tests/test_game_caracter_js.py checks it).
"""

from __future__ import annotations

from typing import NamedTuple

from ..core.lang import Text, tr
from .consejeros_es import CHARACTERS, quote_doc


class Trait(NamedTuple):
    m_es: str  # the Spanish adjective, masculine
    f_es: str  # and feminine
    en: str
    rule: Text  # the request it asks for, said without a figure


# The single source of the traits' words and rules. "Median" is over the requests its ministry asks in the pool.
TRAITS: dict[str, Trait] = {
    "audaz": Trait("audaz", "audaz", "bold",
                   tr("Pide los encargos de tres condiciones.", "Asks for the requests with three conditions.")),
    "prudente": Trait("prudente", "prudente", "cautious",
                      tr("Pide los encargos de dos condiciones.", "Asks for the requests with two conditions.")),
    "exigente": Trait("exigente", "exigente", "demanding",
                      tr("Pide los encargos con menos hexágonos válidos que la mediana de su ministerio.",
                         "Asks for the requests with fewer right hexes than its ministry's median.")),
    "ahorrador": Trait("ahorrador", "ahorradora", "thrifty",
                       tr("Pide los encargos con más hexágonos válidos que la mediana de su ministerio.",
                          "Asks for the requests with more right hexes than its ministry's median.")),
    "andariego": Trait("andariego", "andariega", "roving",
                       tr("Pide los encargos que se cumplen en más provincias que la mediana de su ministerio.",
                          "Asks for the requests met in more provinces than its ministry's median.")),
    "curioso": Trait("curioso", "curiosa", "curious",
                     tr("Pide los encargos cuyas condiciones son todas de ministerios distintos.",
                        "Asks for the requests whose conditions all belong to different ministries.")),
    "campero": Trait("campero", "campera", "outdoorsy",
                     tr("Pide los encargos que también piden algo del terreno o del clima.",
                        "Asks for the requests that also ask for something of the land or the climate.")),
    "nostalgico": Trait("nostálgico", "nostálgica", "nostalgic",
                        tr("Pide los encargos que también piden castillo, museo, fiesta o monumentos.",
                           "Asks for the requests that also ask for a castle, a museum, a fiesta or monuments.")),
    "sociable": Trait("sociable", "sociable", "sociable",
                      tr("Pide los encargos que también piden algo de la gente: renta, hospital, densidad o bares.",
                         "Asks for the requests that also ask for something about people: income, a hospital, "
                         "density or bars.")),
    "inventivo": Trait("inventivo", "inventiva", "inventive",
                       tr("Pide los encargos que también piden fibra, sol o viento.",
                          "Asks for the requests that also ask for fibre, sun or wind.")),
}


class Cast(NamedTuple):
    trait: str
    fem: bool  # the Spanish adjective takes its feminine form
    evidence: Text  # a literal substring of the character's fit or shown quote, in each language


def C(trait: str, es: str, en: str, fem: bool = False) -> Cast:
    return Cast(trait, fem, tr(es, en))


# Character id → its trait, with the words it rests on (F208: our reading, from the roster).
CAST: dict[str, Cast] = {
    # Economía
    "sancho-panza": C("ahorrador", "ni pierdo ni gano", "I neither lose nor gain"),
    "lazarillo-de-tormes": C("andariego", "Sirvió a nueve amos", "He served nine masters"),
    "fortunata": C("sociable", "vendedores de huevos y aves", "selling eggs and poultry", fem=True),
    "martin-de-azpilcueta": C("ahorrador", "el dinero vale más donde y cuando hay gran falta de él",
                              "money is worth more where and when it is very scarce"),
    # Hacienda
    "juan-de-mariana": C("ahorrador", "aprovecharse de sus haciendas", "helping oneself to their property"),
    "francisco-de-quevedo": C("audaz", "Satirizó el poder del dinero", "He mocked the power of money"),
    "mariano-jose-de-larra": C("exigente", "Retrató la lentitud de la administración española",
                               "He portrayed the slowness of Spanish officialdom"),
    "francisco-torquemada": C("ahorrador", "lleva la cuenta de quién paga y quién no",
                              "keeps count of who pays and who does not"),
    "isabel-la-catolica": C("prudente", "ordenó que los oficios de la hacienda no se dieran a extranjeros",
                            "she ordered that the offices of the treasury should not go to foreigners", fem=True),
    # Energía
    "don-quijote": C("audaz", "con quien pienso hacer batalla", "I mean to engage in battle"),
    "narcis-monturiol": C("inventivo", "Construyó el Ictíneo II", "He built the Ictíneo II"),
    "jose-de-espronceda": C("campero", "las llanuras extremeñas", "the Extremadura plains"),
    "fausto-elhuyar": C("exigente", "Aisló el wolframio", "He isolated tungsten"),
    # Conocimiento
    "alfonso-x": C("prudente", "se guian por consello dellos", "guided by their counsel"),
    "ramon-y-cajal": C("exigente", "escultor de su propio cerebro", "the sculptor of his own brain"),
    "pardo-bazan": C("audaz", "Primera catedrática de universidad en España",
                     "The first woman to hold a university chair in Spain", fem=True),
    "torres-quevedo": C("inventivo", "ajedrecista automático", "chess automaton"),
    "licenciado-vidriera": C("campero", "Hijo de labrador pobre", "Son of a poor farmhand"),
    # Territorio
    "antonio-machado": C("campero", "altos llanos y yermos y roquedas", "high plains, of wastes and rocky ground"),
    "joaquin-costa": C("inventivo", "obras hidráulicas", "waterworks"),
    "pepita-jimenez": C("exigente", "sabe de labranza más que los hombres del pueblo",
                        "knows more of farming than the village men", fem=True),
    "jovellanos": C("campero", "el informe sobre la ley agraria", "the report on the agrarian law"),
    # Ejército
    "el-cid": C("audaz", "vive de la guerra y del botín", "lives by war"),
    "cervantes-soldado": C("andariego", "cinco años cautivo en Argel", "five years a captive in Algiers"),
    "maria-pita": C("audaz", "fue por su persona a pelear", "went in person to fight", fem=True),
    "agustina-de-aragon": C("audaz", "Artillera en la defensa de Zaragoza", "An artillerywoman in the defence of Zaragoza",
                            fem=True),
    "gran-capitan": C("exigente", "Reorganizó la infantería castellana", "He reorganised the Castilian infantry"),
    # Cultura
    "goya": C("curioso", "explica el país mejor que muchos libros", "explains the country better than many books"),
    "don-juan-tenorio": C("audaz", "la hubiera a una carta puesto", "would have staked it on a card"),
    "max-estrella": C("sociable", "la bohemia madrileña", "Madrid's bohemia"),
    "santa-teresa": C("andariego", "sabe de piedra, de fe y de caminos", "she knows stone, faith and roads", fem=True),
    "becquer": C("nostalgico", "llorando los monumentos que se perdían", "mourning the monuments being lost"),
    # Población
    "rosalia-de-castro": C("campero", "las aldeas que se vaciaban", "the villages it emptied", fem=True),
    "unamuno": C("exigente", "la que cuenta el padrón", "the life the Padrón counts"),
    "mesonero-romanos": C("sociable", "retrató a los provincianos que llenaban la corte",
                          "he portrayed the provincials who filled the capital"),
    "perez-galdos": C("curioso", "retrató la sociedad española entera", "portrayed the whole of Spanish society"),
    # Prosperidad
    "arturo-soria": C("inventivo", "Ideó la Ciudad Lineal", "He devised the Ciudad Lineal"),
    "concepcion-arenal": C("sociable", "Visitadora de prisiones", "A prison visitor", fem=True),
    "bernarda-alba": C("prudente", "hemos tapiado con ladrillos puertas y ventanas",
                       "we have bricked up the doors and windows", fem=True),
    "pablos-buscon": C("ahorrador", "sabe lo que es vivir sin renta", "he knows what living without income is"),
    "cerda": C("exigente", "contó familias, viviendas y alquileres antes de trazar una calle",
               "he counted families, dwellings and rents before drawing a single street"),
    # Comercio
    "ramon-muntaner": C("audaz", "el mar ha de dominar", "must hold the sea"),
    "marques-de-salamanca": C("inventivo", "Promotor del ferrocarril", "Promoter of the Madrid-Aranjuez railway"),
    "elcano": C("andariego", "alrededor del mundo", "round the world"),
    "rinconete": C("ahorrador", "almojarifazgo de ladrones", "duty on the right of thieving"),
    # Explorador
    "jorge-juan": C("exigente", "averiguar el verdadero valor de un grado terrestre",
                    "find out the true value of one degree of the Earth"),
    "cabeza-de-vaca": C("andariego", "cruzó a pie el sur de Norteamérica", "crossed the south of North America on foot"),
    "rosaura": C("prudente", "preguntando por dónde va", "asking which way she is going", fem=True),
    "egeria": C("curioso", "como soy bastante curiosa", "as I am very inquisitive", fem=True),
}


def word(cid: str) -> Text:
    """The trait's adjective for a character, in its Spanish gender."""
    c = CAST[cid]
    t = TRAITS[c.trait]
    return tr(t.f_es if c.fem else t.m_es, t.en)


def doc(cid: str) -> dict:
    """A character's `trait` as consejeros_<key>.json carries it (A216)."""
    c = CAST[cid]
    return {"id": c.trait, "word": word(cid), "rule": TRAITS[c.trait].rule, "evidence": c.evidence}


def _texts(c: dict) -> dict[str, list[str]]:
    """The texts a character's evidence may be copied from: its fit and the quote the page shows, in each language."""
    ch = CHARACTERS[c["id"]]
    q = quote_doc(c, ch)
    return {"es": [c["fit"], *([q["text"]["es"]] if q else [])], "en": [ch.fit_en, *([q["text"]["en"]] if q else [])]}


def problems(roster: dict) -> list[str]:
    """What breaks the casting against the roster (consejeros_es.load_picks()): a character with no trait or a trait
    for no character, an unknown trait, or evidence that is not word for word in the character's fit or shown quote."""
    out = []
    ids = [c["id"] for m in roster["ministries"] for c in m["characters"]]
    if missing := sorted(set(ids) - set(CAST)):
        out.append(f"no trait for {', '.join(missing)}")
    if extra := sorted(set(CAST) - set(ids)):
        out.append(f"a trait for no character: {', '.join(extra)}")
    for m in roster["ministries"]:
        for c in m["characters"]:
            cast = CAST.get(c["id"])
            if not cast:
                continue
            if cast.trait not in TRAITS:
                out.append(f"{c['id']}: unknown trait {cast.trait}")
            for lang, texts in _texts(c).items():
                if not cast.evidence[lang] or not any(cast.evidence[lang] in s for s in texts):
                    out.append(f"{c['id']}: «{cast.evidence[lang]}» is not in its fit or quote ({lang})")
    return out

"""The advisors' voices (DECISIONS A121-A124, E346-E356, F141-F142): who speaks for each ministry, what each one may
count, and the lines each one says. A helper without build(); pipeline/build/spain_consejeros.py reads it.

- `pipeline/sources/es/data/consejeros_citas.json` is the curated roster: for each of the 11 ministries its characters,
  the `fit` sentence, and the real quote with its work, link and translator. It is the one source of truth for those
  texts; this module adds only what the roster does not hold (initials, the English of `fit`, the locator in both
  languages, who translated what). `consejeros_citas_ejercito.json` fills the Ejército quotes the roster left empty,
  each with its verbatim text, document, link and a verified confidence (`ejercito_quote`).
- `MEASURES`: every number a line says, and only those (tests/test_consejeros.py checks that each is used), each read
  from a web data file the Spain build already writes, with its source in sources.json, its level (Spain, a province,
  an urban area, a site, a hex, a road route), its direction and the notes the line must show; none reads a yield that
  spain.py shares out below the level its source publishes (`APPORTIONED`).
- `Template`: a line in a character's voice, bound to one measure and one operation; the lines themselves are in
  consejeros_frases.py.
- The rules a template must keep: `BANNED_ES`/`BANNED_EN` (words that judge a place), `POLITICS`, `DENY` (measures a
  voice never uses) and the direction rule (`allowed_ops`).
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NamedTuple

from ..core.lang import Text, and_list, num, pct, tr
from ..sources.es.hora_oficial import clock_lead
from .game_copy import rounded, rounded_change, rounded_pct
from .texts_es import EN_MONTHS, MONTHS

DATA = Path(__file__).resolve().parents[1] / "sources" / "es" / "data"
PICKS = DATA / "consejeros_citas.json"
EJERCITO = DATA / "consejeros_citas_ejercito.json"

# --- ministries -----------------------------------------------------------------------------------------------------

# Ministry key → (advisor panel id, section inside that panel). Hacienda is a section of the Economy panel.
MINISTRIES = {
    "economy": ("economy", None), "energy": ("energy", None), "hacienda": ("economy", "hacienda"),
    "knowledge": ("knowledge", None), "land": ("land", None), "military": ("military", None),
    "culture": ("culture", None), "people": ("people", None), "prosperity": ("prosperity", None),
    "commerce": ("commerce", None), "explorer": ("explorer", None),
}
PANELS = ("energy", "economy", "people", "prosperity", "knowledge", "land", "military", "commerce", "culture", "explorer")


def load_picks() -> dict:
    """The curated roster, with the Ejército quotes merged in where the roster has none (`ejercito_quote`)."""
    picks = json.loads(PICKS.read_text(encoding="utf-8"))
    extra = {e["id"]: e for e in json.loads(EJERCITO.read_text(encoding="utf-8"))} if EJERCITO.exists() else {}
    for m in picks["ministries"]:
        for c in m["characters"]:
            q = ejercito_quote(extra.get(c["id"])) if not c["quote_es"] else None
            if q:
                c.update(q)
    return picks


def ejercito_quote(e: dict | None) -> dict | None:
    """An entry of consejeros_citas_ejercito.json as the roster's quote fields, only when it has a verbatim text, its
    English, a document, a link (each link was opened when the entry was added) and either a confidence that starts with
    "High" or David's `accepted_by`: an entry its own research left lower waits until he takes it (DECISIONS A124, A186)."""
    if not e or not e.get("found") or not all(e.get(k) for k in ("quote_es", "quote_en", "quote_source", "quote_url")):
        return None
    if not (str(e.get("confidence", "")).startswith("High") or e.get("accepted_by")):
        return None
    return {"quote_es": e["quote_es"], "quote_en": e["quote_en"], "quote_en_note": "traducción propia",
            "quote_source": e["quote_source"], "quote_url": e["quote_url"]}


# --- characters -----------------------------------------------------------------------------------------------------


def W(title: str, en: str | None = None) -> Text:
    """A work's title: as it is written in Spanish, and in English its established English title or the same title
    between “” (E353)."""
    return tr(title, en or f"“{title}”")


@dataclass(frozen=True)
class Character:
    initials: str
    tagline: Text  # the work or the era, under the name
    fit_en: str  # the English of the roster's `fit`
    work: Text | None = None  # the quote's work or document: its title (W), or our label of a document in both languages
    locator: Text | None = None  # where in the work
    translator: tuple[str, int] | None = None  # the published English translation, when there is one
    cited_in: Text | None = None  # where a quote read second-hand was read (F142)
    lang: str = "es"  # the language the quote was written in
    show: tuple[str, str] | None = None  # (es, en) when only part of the roster's quote is shown (E354)


CHARACTERS: dict[str, Character] = {
    # Economía
    "sancho-panza": Character(
        "SP", tr("Don Quijote, segunda parte (1615)", "Don Quixote, Part II (1615)"),
        "He governed the isle of Barataria for ten days and left it without a penny.",
        W("Don Quijote de la Mancha", "Don Quixote"), tr("segunda parte (1615), cap. LIII", "Part II (1615), ch. 53"),
        ("John Ormsby", 1885)),
    "lazarillo-de-tormes": Character(
        "LT", tr("La vida de Lazarillo de Tormes (1554)", "“Lazarillo de Tormes” (1554)"),
        "He served nine masters and ended up with a royal post as town crier of wines in Toledo.",
        W("La vida de Lazarillo de Tormes"), tr("tratado séptimo", "seventh chapter")),
    "fortunata": Character(
        "F", tr("Benito Pérez Galdós, Fortunata y Jacinta (1887)", "Benito Pérez Galdós, “Fortunata y Jacinta” (1887)"),
        "Daughter of a family selling eggs and poultry on the Cava de San Miguel, in Madrid.",
        W("Fortunata y Jacinta"), tr("parte primera, cap. III, sección IV", "part one, ch. 3, section 4")),
    "martin-de-azpilcueta": Character(
        "MA", tr("Navarra (Barásoain), 1492-1586; Escuela de Salamanca", "Navarre (Barásoain), 1492-1586; School of Salamanca"),
        "In 1556 he explained that prices and wages depend on how much money circulates in each land.",
        W("Comentario resolutorio de cambios"), tr("Salamanca, 1556, cap. XII, n. 51", "Salamanca, 1556, ch. 12, no. 51"),
        cited_in=tr("leída en J. L. Paradinas, El pensamiento económico de la Escuela de Salamanca (Fundación Orotava), "
                    "con la ortografía modernizada",
                    "read in J. L. Paradinas, “El pensamiento económico de la Escuela de Salamanca” (Fundación Orotava), "
                    "in modern spelling")),
    # Energía y recursos
    "don-quijote": Character(
        "DQ", tr("Don Quijote, primera parte (1605)", "Don Quixote, Part I (1605)"),
        "He took the windmills of the Montiel plain, in La Mancha, for giants.",
        W("Don Quijote de la Mancha", "Don Quixote"), tr("primera parte (1605), cap. VIII", "Part I (1605), ch. 8"), ("John Ormsby", 1885)),
    "narcis-monturiol": Character(
        "NM", tr("Figueres (Girona), 1819-1885; Ictíneo I y II", "Figueres (Girona), 1819-1885; Ictíneo I and II"),
        "He built the Ictíneo II, a submarine with an engine that ran without air.",
        W("Ensayo sobre el arte de navegar por debajo del agua"),
        tr("Barcelona, 1891, cap. III, «Idea general del Ictíneo», pp. 52-53",
           "Barcelona, 1891, ch. 3, “Idea general del Ictíneo”, pp. 52-53")),
    "jose-de-espronceda": Character(
        "JE", tr("Almendralejo (Badajoz), 1808-1842; «Al sol. Himno»", "Almendralejo (Badajoz), 1808-1842; “Al sol. Himno”"),
        "He wrote a hymn to the sun, the source of the solar power of the Extremadura plains.",
        W("Al sol. Himno"), tr("versos 1-2", "lines 1-2")),
    "fausto-elhuyar": Character(
        "FE", tr("Logroño, 1755-1833; Seminario de Bergara; minas de Nueva España",
                 "Logroño, 1755-1833; Bergara Seminary; mines of New Spain"),
        "He isolated tungsten in Bergara in 1783 and ran the mines of New Spain.",
        W("Análisis químico del volfram"),
        tr("con Juan José de Elhuyar, Extractos de las Juntas Generales de la Real Sociedad Bascongada, 1783",
           "with his brother Juan José, “Extractos de las Juntas Generales de la Real Sociedad Bascongada”, 1783"),
        cited_in=tr("leída en E. J. Baran, Anales de la Academia Nacional de Ciencias Exactas, Físicas y Naturales "
                    "(Argentina), 2014",
                    "read in E. J. Baran, “Anales de la Academia Nacional de Ciencias Exactas, Físicas y Naturales” "
                    "(Argentina), 2014")),
    # Hacienda
    "juan-de-mariana": Character(
        "JM", tr("Talavera de la Reina, 1536-1624; Tratado sobre la moneda de vellón (1609)",
                 "Talavera de la Reina, 1536-1624; treatise on the vellón coinage (1609)"),
        "He argued that debasing the coinage without the people's consent is a hidden tax.",
        W("Tratado y discurso sobre la moneda de vellón"), tr("1609, cap. III", "1609, ch. 3")),
    "francisco-de-quevedo": Character(
        "FQ", tr("Madrid, 1580-1645; «Poderoso caballero es don Dinero»",
                 "Madrid, 1580-1645; “Poderoso caballero es don Dinero”"),
        "He mocked the power of money and its road from the Indies to Spain and on to the bankers of Genoa.",
        W("Poderoso caballero es don Dinero"), tr("letrilla satírica, estrofa 2", "satirical letrilla, stanza 2")),
    "mariano-jose-de-larra": Character(
        "ML", tr("Madrid, 1809-1837; «Vuelva usted mañana» (1833)", "Madrid, 1809-1837; “Vuelva usted mañana” (1833)"),
        "He portrayed the slowness of Spanish officialdom, which leaves every matter for tomorrow.",
        W("Vuelva usted mañana"),
        tr("Revista Española, 14 de enero de 1833; lo dice un portero del artículo",
           "Revista Española, 14 January 1833; a doorman in the article says it")),
    "francisco-torquemada": Character(
        "FT", tr("Benito Pérez Galdós, Torquemada en la hoguera (1889)",
                 "Benito Pérez Galdós, “Torquemada en la hoguera” (1889)"),
        "A Madrid moneylender who lends at interest and keeps count of who pays and who does not.",
        W("Torquemada en la hoguera"), tr("cap. VII; lo piensa para sí", "ch. 7; he thinks it to himself")),
    "isabel-la-catolica": Character(
        "IC", tr("Madrigal de las Altas Torres, 1451-1504; reina de Castilla",
                 "Madrigal de las Altas Torres, 1451-1504; queen of Castile"),
        "In her will she ordered that the offices of the treasury should not go to foreigners.",
        tr("Testamento de Isabel la Católica", "Will of Isabella the Catholic"),
        tr("Medina del Campo, 12 de octubre de 1504, cláusula de los oficios", "Medina del Campo, 12 October 1504, clause on offices")),
    # Conocimiento
    "alfonso-x": Character(
        "AX", tr("Toledo, 1221-1284; Siete Partidas", "Toledo, 1221-1284; Siete Partidas"),
        "He laid down the law on the Estudios generales and their masters: the first university rules of Castile.",
        W("Siete Partidas"),
        tr("Partida II, título XXXI, proemio (edición de Gregorio López, 1555)",
           "Partida II, title 31, preamble (Gregorio López edition, 1555)")),
    "ramon-y-cajal": Character(
        "RC", tr("Petilla de Aragón, 1852 - Madrid, 1934; Nobel de Medicina en 1906",
                 "Petilla de Aragón, 1852 - Madrid, 1934; Nobel Prize in Medicine, 1906"),
        "Nobel Prize in Medicine in 1906; he wrote the handbook on how a researcher is made.",
        W("Reglas y consejos sobre investigación científica"),
        tr("prólogo de la segunda edición (1899)", "preface to the second edition (1899)")),
    "pardo-bazan": Character(
        "PB", tr("A Coruña, 1851 - Madrid, 1921", "A Coruña, 1851 - Madrid, 1921"),
        "The first woman to hold a university chair in Spain; she defended women's education at the 1892 Teaching Congress.",
        W("La educación del hombre y la de la mujer"),
        tr("Congreso Pedagógico Hispano-Portugués-Americano, 16 de octubre de 1892",
           "Hispano-Portuguese-American Teaching Congress, 16 October 1892"),
        cited_in=tr("leída en un material del Ministerio de Educación (INTEF) que cita Algo de feminismo y otros "
                    "escritos combativos (Alianza, 2021, p. 146)",
                    "read in a Ministry of Education (INTEF) handout that quotes “Algo de feminismo y otros escritos "
                    "combativos” (Alianza, 2021, p. 146)")),
    "torres-quevedo": Character(
        "TQ", tr("Santa Cruz de Iguña (Molledo, Cantabria), 1852 - Madrid, 1936; el ajedrecista y el telekino",
                 "Santa Cruz de Iguña (Molledo, Cantabria), 1852 - Madrid, 1936; the chess automaton and the telekino"),
        "Engineer of the chess automaton and the telekino; he defined Automatics as a science.",
        W("Ensayos sobre Automática"),
        tr("Revista de la Real Academia de Ciencias Exactas, Físicas y Naturales, 1913 (publicado en 1914)",
           "“Revista de la Real Academia de Ciencias Exactas, Físicas y Naturales”, 1913 (published 1914)"),
        cited_in=tr("leída en La Gaceta de la Real Sociedad Matemática Española",
                    "read in “La Gaceta de la Real Sociedad Matemática Española”")),
    "licenciado-vidriera": Character(
        "LV", tr("Cervantes, Novelas ejemplares (1613)", "Cervantes, Exemplary Novels (1613)"),
        "Son of a poor farmhand who graduates in law at Salamanca by sheer study.",
        W("El licenciado Vidriera"), tr("Novelas ejemplares, al comienzo", "Exemplary Novels, at the beginning"),
        ("Walter K. Kelly", 1846)),
    # Territorio
    "antonio-machado": Character(
        "AM", tr("Sevilla, 1875 - Colliure, 1939; Campos de Castilla (1912)",
                 "Seville, 1875 - Collioure, 1939; “Campos de Castilla” (1912)"),
        "He put the fields of Soria and the Castile of the Generation of '98 into verse.",
        W("Campos de Castilla"), tr("«A orillas del Duero», versos 34-36", "“A orillas del Duero”, lines 34-36")),
    "joaquin-costa": Character(
        "JC", tr("Monzón, 1846 - Graus, 1911", "Monzón, 1846 - Graus, 1911"),
        "Advocate of water policy and land reform; he wrote on irrigation, trees and agrarian collectivism.",
        W("Crisis política de España"),
        tr("discurso en los Juegos Florales de Salamanca, 15 de septiembre de 1901 (3.ª ed., 1914, pp. 125-126)",
           "speech at the Salamanca Floral Games, 15 September 1901 (3rd ed., 1914, pp. 125-126)")),
    "pepita-jimenez": Character(
        "PJ", tr("Juan Valera, Pepita Jiménez (1874)", "Juan Valera, “Pepita Jiménez” (1874)"),
        "A rich widow who runs her market gardens, vineyards and olive groves and knows more of farming than the village men.",
        W("Pepita Jiménez"), tr("carta de don Luis del 8 de abril; la escribe él sobre ella",
                             "Don Luis's letter of 8 April; he writes it about her")),
    "jovellanos": Character(
        "GJ", tr("Gijón, 1744 - Puerto de Vega (Navia, Asturias), 1811; Informe sobre la ley agraria (1795)",
                 "Gijón, 1744 - Puerto de Vega (Navia, Asturias), 1811; report on the agrarian law (1795)"),
        "He wrote the report on the agrarian law for the Madrid Economic Society.",
        W("Informe en el expediente de Ley Agraria"),
        tr("Madrid, Sancha, 1795, § 19", "Madrid, Sancha, 1795, § 19")),
    # Ejército
    "el-cid": Character(
        "RD", tr("Cantar de mio Cid (h. 1200)", "“Cantar de mio Cid” (c. 1200)"),
        "A frontier warlord who lives by war; he knows strongholds and hosts.",
        W("Cantar de mio Cid"), tr("cantar I, tirada 35, versos 720-721", "first cantar, laisse 35, lines 720-721")),
    "cervantes-soldado": Character(
        "MC", tr("Alcalá de Henares, 1547 - Madrid, 1616; soldado en Lepanto (1571)",
                 "Alcalá de Henares, 1547 - Madrid, 1616; soldier at Lepanto (1571)"),
        "A soldier of the tercios wounded at Lepanto; five years a captive in Algiers.",
        W("Don Quijote de la Mancha", "Don Quixote"), tr("segunda parte (1615), prólogo al lector", "Part II (1615), preface to the reader"),
        ("John Ormsby", 1885)),
    "maria-pita": Character(
        "MP", tr("A Coruña, 1565-1643; defensa de A Coruña en 1589", "A Coruña, 1565-1643; defence of A Coruña in 1589"),
        "She defended the walls of A Coruña during the siege by the English fleet.",
        tr("Memorial de Mayor Fernández de Cámara a Felipe II", "Petition of Mayor Fernández de Cámara to Philip II"),
        tr("Madrid, h. 1596; Archivo General de Simancas, Cámara de Castilla, legajo 772; escrito en tercera persona",
           "Madrid, c. 1596; “Archivo General de Simancas”, “Cámara de Castilla”, file 772; written in the third person"),
        cited_in=tr("transcrito por Fernando López Rodríguez, Anales del Instituto de Estudios Madrileños LXIII (2023), "
                    "p. 162, nota 14",
                    "transcribed by Fernando López Rodríguez, “Anales del Instituto de Estudios Madrileños” LXIII "
                    "(2023), p. 162, note 14")),
    "agustina-de-aragon": Character(
        "AA", tr("Barcelona, 1786 - Ceuta, 1857; Sitios de Zaragoza (1808-1809)",
                 "Barcelona, 1786 - Ceuta, 1857; sieges of Zaragoza (1808-1809)"),
        "An artillerywoman in the defence of Zaragoza against Napoleon's army.",
        tr("Memorial de Agustina Zaragoza a la Junta Suprema Central", "Petition of Agustina Zaragoza to the Supreme Central Junta"),
        tr("Sevilla, 12 de agosto de 1809; escrito en tercera persona", "Seville, 12 August 1809; written in the third person"),
        cited_in=tr("transcrito en ArteHistoria, Mujeres heroicas, nota 76",
                    "transcribed in ArteHistoria, “Mujeres heroicas”, note 76")),
    "gran-capitan": Character(
        "GC", tr("Montilla, 1453 - Loja, 1515; guerras de Italia", "Montilla, 1453 - Loja, 1515; Italian Wars"),
        "He reorganised the Castilian infantry and won Cerignola and the Garigliano in the Italian Wars.",
        tr("Carta a los Reyes Católicos", "Letter to the Catholic Monarchs"), tr("Barletta, 29 de marzo de 1503", "Barletta, 29 March 1503"),
        cited_in=tr("en Antonio Rodríguez Villa (ed.), Crónicas del Gran Capitán (Madrid, 1908), carta 14",
                    "in Antonio Rodríguez Villa (ed.), “Crónicas del Gran Capitán” (Madrid, 1908), letter 14")),
    # Cultura
    "goya": Character(
        "FG", tr("Fuendetodos (Zaragoza), 1746 - Burdeos, 1828", "Fuendetodos (Zaragoza), 1746 - Bordeaux, 1828"),
        "Court painter and engraver; his work fills the Prado and explains the country better than many books.",
        W("Los Caprichos"), tr("estampa 43 (1799), inscripción al pie", "plate 43 (1799), inscription below")),
    "don-juan-tenorio": Character(
        "JT", tr("José Zorrilla, Don Juan Tenorio (1844)", "José Zorrilla, “Don Juan Tenorio” (1844)"),
        "He returns to the pantheon his father raised with all his fortune; the play is staged every November for All Saints.",
        W("Don Juan Tenorio"), tr("parte segunda, acto primero, escena III", "part two, act one, scene 3")),
    "max-estrella": Character(
        "ME", tr("Valle-Inclán, Luces de bohemia (1920, 1924)", "Valle-Inclán, “Luces de bohemia” (1920, 1924)"),
        "A blind poet of Madrid's bohemia; he defines Spanish art by looking at Goya.",
        W("Luces de bohemia"), tr("escena duodécima", "scene 12")),
    "santa-teresa": Character(
        "ST", tr("Ávila, 1515-1582", "Ávila, 1515-1582"),
        "She founded seventeen convents across half of Spain; she knows stone, faith and roads.",
        W("Nada te turbe"), tr("versos 1-4", "lines 1-4")),
    "becquer": Character(
        "GB", tr("Sevilla, 1836-1870; Cartas desde mi celda (1864)", "Seville, 1836-1870; “Cartas desde mi celda” (1864)"),
        "He wrote the Letters from my Cell at the monastery of Veruela, mourning the monuments being lost.",
        W("Cartas desde mi celda"), tr("carta IV, monasterio de Veruela, 1864", "letter 4, monastery of Veruela, 1864")),
    # Población
    "rosalia-de-castro": Character(
        "RC", tr("Santiago de Compostela, 1837 - Padrón, 1885", "Santiago de Compostela, 1837 - Padrón, 1885"),
        "She sang of Galician emigration and of the villages it emptied.",
        W("Follas novas"), tr("1880, «Pra Habana», V", "1880, “Pra Habana”, 5"), lang="gl"),
    "unamuno": Character(
        "MU", tr("Bilbao, 1864 - Salamanca, 1936", "Bilbao, 1864 - Salamanca, 1936"),
        "He coined “intrahistoria”: the quiet life of the millions who never reach the books, the life the Padrón counts.",
        W("En torno al casticismo"), tr("1895, I: «La tradición eterna»", "1895, part 1: “La tradición eterna”")),
    "mesonero-romanos": Character(
        "MR", tr("Madrid, 1803-1882; Escenas matritenses", "Madrid, 1803-1882; “Escenas matritenses”"),
        "Chronicler of Madrid and author of its Manual; he portrayed the provincials who filled the capital.",
        W("Escenas matritenses"), tr("«La posada o España en Madrid» (1839), II", "“La posada o España en Madrid” (1839), 2")),
    "perez-galdos": Character(
        "BG", tr("Las Palmas de Gran Canaria, 1843 - Madrid, 1920", "Las Palmas de Gran Canaria, 1843 - Madrid, 1920"),
        "A Canary Islander who portrayed the whole of Spanish society in the Episodios and the contemporary novels.",
        W("La sociedad presente como materia novelable"),
        tr("discurso de ingreso en la Real Academia Española, 7 de febrero de 1897",
           "address on joining the Real Academia Española, 7 February 1897")),
    # Prosperidad y vivienda
    "arturo-soria": Character(
        "AS", tr("Madrid, 1844-1920; la Ciudad Lineal", "Madrid, 1844-1920; the Ciudad Lineal"),
        "He devised the Ciudad Lineal to give each family a cheap and healthy home.",
        W("Diez principios fundamentales de la Ciudad Lineal"), tr("principio quinto (1913)", "fifth principle (1913)"),
        cited_in=tr("citado en Revista de Indias 53 (198), 1993, nota 2, que recuerda que el lema viene de la novela "
                    "L'anno 3000 de Paolo Mantegazza",
                    "quoted in “Revista de Indias” 53 (198), 1993, note 2, which notes that the motto comes from Paolo "
                    "Mantegazza's novel “L'anno 3000”")),
    "concepcion-arenal": Character(
        "CA", tr("Ferrol, 1820 - Vigo, 1893", "Ferrol, 1820 - Vigo, 1893"),
        "A prison visitor and student of pauperism; she weighed wages against rent.",
        W("La instrucción del obrero"), tr("I (1896)", "part 1 (1896)")),
    "bernarda-alba": Character(
        "BA", tr("Federico García Lorca, La casa de Bernarda Alba (1936)",
                 "Federico García Lorca, “La casa de Bernarda Alba” (1936)"),
        "A widow who shuts her house for eight years of mourning; her whole world is the home.",
        W("La casa de Bernarda Alba"), tr("acto primero", "act one"),
        show=("Haceros cuenta que hemos tapiado con ladrillos puertas y ventanas.",
              "Consider that we have bricked up the doors and windows.")),
    "pablos-buscon": Character(
        "PB", tr("Quevedo, Historia de la vida del Buscón (1626)", "Quevedo, “Historia de la vida del Buscón” (1626)"),
        "A rogue who went hungry in the boarding house of the dominie Cabra; he knows what living without income is.",
        W("Historia de la vida del Buscón"), tr("libro primero, cap. III", "book one, ch. 3")),
    "cerda": Character(
        "IC", tr("Centelles (Barcelona), 1815 - Caldas de Besaya (Los Corrales de Buelna, Cantabria), 1876; el Ensanche de "
                 "Barcelona",
                 "Centelles (Barcelona), 1815 - Caldas de Besaya (Los Corrales de Buelna, Cantabria), 1876; the Barcelona "
                 "Eixample"),
        "Engineer of the Barcelona Eixample; he counted families, dwellings and rents before drawing a single street.",
        W("Teoría general de la urbanización"), tr("1867, tomo I, p. 37", "1867, vol. 1, p. 37"),
        cited_in=tr("leída en Tort-Donada y Santasusagna-Riu, Virajes 20 (1), 2018",
                    "read in Tort-Donada and Santasusagna-Riu, “Virajes” 20 (1), 2018")),
    # Comercio
    "ramon-muntaner": Character(
        "RM", tr("Peralada (Empordà), 1265-1336; cronista de la Corona de Aragón",
                 "Peralada (Empordà), 1265-1336; chronicler of the Crown of Aragon"),
        "Chronicler, merchant and admiral of the Crown of Aragon; his Chronicle lives on galleys, ships and Mediterranean ports.",
        W("Crònica"), tr("cap. CCLXXII, sermón en verso sobre la armada de Cerdeña (edición de Karl Lanz, 1844)",
                      "ch. 272, verse sermon on the Sardinian fleet (Karl Lanz edition, 1844)"), lang="ca"),
    "marques-de-salamanca": Character(
        "JS", tr("Málaga, 1811-1883; banquero y promotor de ferrocarriles", "Málaga, 1811-1883; banker and railway promoter"),
        "Promoter of the Madrid-Aranjuez railway (1851) and other lines in Spain and abroad; banker and stock trader.",
        tr("Nota a Manuel Agustín de Heredia", "Note to Manuel Agustín de Heredia"), tr("al devolverle el préstamo de 1836", "on repaying the 1836 loan"),
        cited_in=tr("citada por Villacorta Hernández, De Computis 22 (2), 2025, nota 17, que la toma de Alvarado (2018)",
                    "quoted by Villacorta Hernández, “De Computis” 22 (2), 2025, note 17, who takes it from Alvarado "
                    "(2018)")),
    "elcano": Character(
        "JE", tr("Getaria (Gipuzkoa), h. 1487-1526; la nao Victoria", "Getaria (Gipuzkoa), c. 1487-1526; the ship Victoria"),
        "He came back in 1522 with the Victoria laden with cloves from the Moluccas: the first trade route round the world.",
        tr("Carta de Elcano a Carlos I", "Elcano's letter to Charles I"),
        tr("Sanlúcar de Barrameda, 6 de septiembre de 1522 (Archivo General de Indias, Patronato 48, R. 20)",
           "Sanlúcar de Barrameda, 6 September 1522 (“Archivo General de Indias”, Patronato 48, R. 20)"),
        cited_in=tr("leída en eXtoikos, número especial 3 (2020)", "read in “eXtoikos”, special issue 3 (2020)")),
    "rinconete": Character(
        "R", tr("Cervantes, Rinconete y Cortadillo (1613)", "Cervantes, “Rinconete and Cortadillo” (1613)"),
        "A porter with a basket in the Seville of the fleet: he carries goods between the markets, the river and the fair, and comes in through the customs house.",
        W("Rinconete y Cortadillo"), tr("Novelas ejemplares (edición de Calpe, 1919)", "Exemplary Novels (Calpe edition, 1919)"),
        ("Walter K. Kelly", 1881)),
    # Explorador
    "jorge-juan": Character(
        "JJ", tr("Novelda (Alicante), 1713-1773; el grado de meridiano en el Ecuador",
                 "Novelda (Alicante), 1713-1773; the degree of meridian at the Equator"),
        "With his fellow officer Ulloa he measured a degree of meridian at the Equator (1736-1744) to fix the figure of the Earth.",
        W("Observaciones astronómicas y phísicas"),
        tr("Madrid, 1748, prólogo", "Madrid, 1748, preface")),
    "cabeza-de-vaca": Character(
        "CV", tr("Jerez de la Frontera, h. 1490-1559; Naufragios", "Jerez de la Frontera, c. 1490-1559; “Naufragios”"),
        "A castaway who crossed the south of North America on foot (1528-1536), trading between peoples as he looked for the way.",
        W("Naufragios"), tr("cap. XVI (Valladolid, 1555)", "ch. 16 (Valladolid, 1555)"), ("Fanny Bandelier", 1905)),
    "rosaura": Character(
        "R", tr("Calderón, La vida es sueño (1635)", "Calderón, “Life is a Dream” (1635)"),
        "She enters lost in the mountains of Poland, asking which way she is going: the traveller looking for her bearings.",
        W("La vida es sueño", "Life is a Dream"), tr("jornada primera, versos 1-2", "first act, lines 1-2"), ("Denis Florence MacCarthy", 1873)),
    "egeria": Character(
        "E", tr("Gallaecia; peregrinación de h. 381-384", "Gallaecia; pilgrimage of c. 381-384"),
        "She went through Sinai, Palestine and Mesopotamia asking what each valley and each mountain was: the first traveller who asks the data.",
        W("Itinerarium Egeriae"), tr("16, 3 (el valle junto al Jordán)", "16.3 (the valley by the Jordan)"),
        ("M. L. McClure & C. L. Feltoe", 1919), lang="la"),
}


def quote_doc(c: dict, ch: Character) -> dict | None:
    """The character's real quote as consejeros_<key>.json carries it, or None without one (E347)."""
    if not c["quote_es"]:
        return None
    es, en = ch.show or (c["quote_es"], c["quote_en"])
    original = es
    if ch.lang != "es":  # "original — Spanish translation"
        original, es = (s.strip() for s in c["quote_es"].split(" — ", 1))
    return {"text": tr(bare(es), bare(en)), "original": bare(original), "original_lang": ch.lang, "work": ch.work,
            "locator": ch.locator, "url": c["quote_url"],
            "translator": {"name": ch.translator[0], "year": ch.translator[1]} if ch.translator else None,
            "cited_in": ch.cited_in}


_MARKS = {"«": "»", "\"": "\"", "“": "”"}


def bare(s: str) -> str:
    """A quote without the quotation marks round the whole of it (and a full stop after them), which the page adds
    itself; marks that open and close a line of dialogue inside it stay."""
    s = s.strip()
    close = _MARKS.get(s[:1])
    if not close:
        return s
    inner = s[1:].removesuffix(".") if s.endswith(close + ".") else s[1:]
    inner = inner.removesuffix(close)
    return s if s[:1] in inner or close in inner else inner


# --- sources --------------------------------------------------------------------------------------------------------

# How a line's fact names its source under «Fuente y contexto»: the publisher, short.
SHORT = {
    "ine_padron": tr("el Padrón del INE", "INE's Padrón"), "ine_censo_ocupados": tr("el Censo del INE", "the INE census"),
    "ine_censo_actividad": tr("el Censo del INE", "the INE census"), "ine_adrh": tr("el INE", "INE"),
    "ine_pib": tr("la Contabilidad Regional del INE", "INE's regional accounts"),
    "ine_censo_formacion": tr("el Censo del INE", "the INE census"),
    "ine_censo_lugar_trabajo": tr("el Censo del INE", "the INE census"),
    "ine_censo2021_indicadores": tr("el Censo de 2021", "the 2021 census"),
    "ine_viviendas_turisticas": tr("el INE", "INE"), "ine_censo_cultivos": tr("el Censo Agrario", "the Censo Agrario"),
    "serpavi": tr("el SERPAVI", "SERPAVI"), "corine": tr("CORINE", "CORINE"),
    "power_plants_es": tr("powerplantmatching", "powerplantmatching"), "igme_minas": tr("el IGME", "IGME"),
    "pvgis_irradiacion": tr("PVGIS", "PVGIS"),
    "aeat_irpf_municipios": tr("la Agencia Tributaria", "the Tax Agency"),
    "conprel_liquidaciones": tr("Hacienda", "the Ministry of Finance"),
    "pmp_entidades_locales": tr("Hacienda", "the Ministry of Finance"),
    "cobertura_banda_ancha": tr("el Ministerio para la Transformación Digital", "the Ministry for Digital Transformation"),
    "siiu_universidades": tr("el SIIU", "SIIU"), "osm_militar": tr("OpenStreetMap", "OpenStreetMap"),
    "puertos_estado": tr("Puertos del Estado", "Puertos del Estado"), "aena_airports": tr("Aena", "Aena"),
    "eptmc": tr("la EPTMC", "the EPTMC survey"),
    "oapn_parques": tr("el OAPN", "the OAPN"), "wikidata_es": tr("Wikidata", "Wikidata"),
    "siu_clases_suelo": tr("el Sistema de Información Urbana", "the Sistema de Información Urbana"),
    "hora_oficial": tr("el huso horario legal (BOE)", "Spain's legal time zone (BOE)"),
    "ine_eet": tr("la Encuesta de Empleo del Tiempo del INE", "INE's Time Use Survey"),
    "horarios_tren": tr("los horarios de Renfe, Ouigo e Iryo", "the timetables of Renfe, Ouigo and Iryo"),
    "simo_aceite": tr("el SIMO del Ministerio de Agricultura", "the Ministry of Agriculture's SIMO"),
    "aeat_comercio_exterior_territorial": tr("las aduanas de la Agencia Tributaria", "the Tax Agency's customs data"),
}

# --- measures -------------------------------------------------------------------------------------------------------


class Row(NamedTuple):
    key: str
    name: object  # str or Text
    value: float
    place: dict | None  # {"states": [idx]} | {"cells": [...], "cell": c}, with "cell" always for a place
    note: Text | None = None  # what the line must add when it names this place (an urban area named otherwise)


LEVELS = ("spain", "province", "urban_area", "site", "hex", "route")
FORMATS = ("int", "pct0", "pct1", "signed1", "eur", "dec1", "dec2", "mtons", "mt", "min1", "t", "clock")
SPAIN = tr("España", "Spain")
NO_YEAR = lambda I: None  # noqa: E731 - a source whose date is a span or a release, not the data's year: no {año}


@dataclass(frozen=True)
class Measure:
    id: str
    level: str
    source: str
    fmt: str
    rows: Callable  # Inputs → list[Row] (one Row, keyed "ES", for level "spain")
    higher_is: str = "neutral"
    lens: str | None = None
    also: tuple[str, ...] = ()  # other sources the figure needs
    caveat: Callable | Text | None = None  # Text, or Inputs → Text
    note: Callable | Text | None = None  # a declared exclusion (Text, or Inputs → Text | None), shown with every line
    national: Callable | None = None  # Inputs → Spain's figure, for a comparison with Spain (`vs="national"`)
    year: Callable | None = None  # Inputs → the data year (NO_YEAR: none); default: the first year in the vintage
    since: Callable | None = None  # Inputs → the first year of a change ({desde})
    gender: str = "f"  # of the place noun, for {puesto}: provincia / área urbana (f), puerto / parque (m)
    # (es, en) patterns a template must contain when the caveat narrows what is counted, so the sentence never gives a
    # part as the whole (81 cathedrals "in Spain" when only those outside a World Heritage site are counted)
    must_say: tuple[str, str] | None = None
    # hash keys that open the lens in a view of its own panel (a browser lens's day and mode), with the lens
    open: dict[str, str] | None = None


def _ratio(a, b):
    return a / b if a is not None and b else None


def _plain(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch)).lower()


def _province_rows(fn) -> Callable:
    """Rows of the 52 provinces of states.json, keyed by their INE code, with fn(Inputs, state) as the value."""
    return lambda I: [Row(s["fips"], s["name"], fn(I, s), {"states": [i], "cell": I.state_cell[i]})
                      for i, s in enumerate(I.states)]


def _area_note(c: dict) -> Text | None:
    """An urban area that cities.json names after its core municipality but AUDES calls something else (Jerez de la
    Frontera, the «Área urbana de la Bahía de Cádiz»): a line that names it says so."""
    full = c.get("full") or ""
    es, en = (full["es"], full["en"]) if isinstance(full, Text) else (full, full)
    if not es or any(_plain(n.strip()) in _plain(es) for n in c["name"].split("/")):
        return None
    return tr(f"el área urbana de {c['name']} es la que el Atlas de las Áreas Urbanas llama {es[:1].lower() + es[1:]}",
              f"the {c['name']} urban area is the one the Atlas of Urban Areas calls “{en}”")


def _city_rows(fn, floor: int = 0) -> Callable:
    """Rows of the 86 urban areas of cities.json (those of `floor` residents or more), keyed by their id."""
    return lambda I: [Row(c["id"], c["name"], fn(I, c), {"cells": list(c["footprint"]), "cell": c["cell"]}, _area_note(c))
                      for c in I.cities if (c.get("population") or 0) >= floor]


def _spain(fn) -> Callable:
    return lambda I: [Row("ES", SPAIN, fn(I), None)]


def _hex_row(I, cell: int, v: float) -> Row:
    """A land hex's row: a hex of Ceuta or Melilla is named as a hex of an autonomous city, never of a province (E349)."""
    s = I.states[I.owner[cell]]
    name = (tr(f"un hexágono de la ciudad autónoma de {s['name']}", f"a hex in the autonomous city of {s['name']}")
            if s["fips"] in CEUTA_MELILLA else
            tr(f"un hexágono de la provincia de {s['name']}", f"a hex in the province of {s['name']}"))
    return Row(str(cell), name, v, {"cells": [cell], "cell": cell})


def _hex_rows(lens: str) -> Callable:
    """Land hexes with a value of the lens, as the map paints them."""
    return lambda I: [_hex_row(I, cell, v) for cell, v in enumerate(I.lens[lens]["values"])
                      if v is not None and I.owner[cell] >= 0]


def _clock_rows(I) -> list[Row]:
    """Land hexes by how many minutes official winter time runs ahead of the mean sun at their centre (hora_oficial
    clock_lead): geometry and the legal offset, so no solar equations here (DECISIONS A149)."""
    return [_hex_row(I, cell, clock_lead(lon)) for cell, (lon, _lat) in I.centres.items()]


def _site_rows(items: Callable, value: Callable) -> Callable:
    return lambda I: [Row(x["id"] if "id" in x else x["name"], x["name"], value(x),
                          {"cells": list(x.get("cells") or [x["cell"]]), "cell": x.get("cell", (x.get("cells") or [None])[0])})
                      for x in items(I)]


def _jobs_share(sector: str):
    return lambda I, x: _ratio(x["jobs"].get(sector), x["employed"])


def _irpf(key: str):
    return lambda I, s: (I.hacienda["irpf"]["provinces"].get(s["fips"]) or {}).get(key)


def _budgets(I, s) -> dict:
    return I.hacienda["budgets"]["provinces"][s["fips"]]


def _budget(key: str):
    return lambda I, s: _ratio(_budgets(I, s)[key], _budgets(I, s)["residents_reporting"])


def _years(text) -> list[int]:
    return [int(y) for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", str(text or ""))]


def _lens_caveat(lens_id: str) -> Callable:
    """The lens's Spain figure says how it was reached (E204), as the comparison legend does."""
    def caveat(I):
        return BASIS.get(I.lens[lens_id].get("national_basis"))
    return caveat


BASIS = {"residents": tr("media por habitante de los municipios con dato", "mean per inhabitant of the municipalities with data"),
         "hexes": tr("media de los hexágonos del mapa", "mean of the map's hexes"),
         "hexes_land": tr("residentes de los hexágonos entre su tierra", "residents of the hexes over their land")}
# The census sections each level's lines name (ine_censo_ocupados): only those a template uses.
JOBS = {"province": ("agriculture", "public_admin", "retail", "finance", "mining", "professional", "health", "education",
                     "information", "arts", "transportation", "manufacturing"),
        "urban_area": ("public_admin", "retail", "education", "agriculture", "information", "professional"),
        "spain": ("arts",)}
# Spain's figures of the lenses a template names (lenses.json `national`), with the format a line writes.
NATIONAL_LENSES = (("municipal_taxes", "eur"), ("bachelors", "pct1"), ("broadband", "pct1"), ("irrigable", "pct0"),
                   ("tourist_homes", "dec2"), ("commuters", "pct1"), ("homeownership", "pct1"), ("income", "eur"),
                   ("developed", "pct1"))
CEUTA_MELILLA = ("51", "52")
NO_CEUTA_MELILLA = tr("sin Ceuta ni Melilla, que son ciudades autónomas y no provincias",
                      "leaving out Ceuta and Melilla, which are autonomous cities rather than provinces")
FORAL_IRPF = tr("sin las cuatro provincias forales, que recaudan su propio IRPF",
                "leaving out the four foral provinces, which collect their own income tax")


def _no_budgets(I) -> Text | None:
    """The provinces whose town halls are not in the budget statistic (CONPREL leaves out Álava's), by name."""
    names = [s["name"] for s in I.states if not _budgets(I, s)["residents_reporting"]]
    if not names:
        return None
    return tr("sin {p}, cuyos ayuntamientos no salen en esa estadística",
              "leaving out {p}, whose town halls are not in that statistic").format(p=and_list(names))


def missing_note(names: list) -> Text:
    """The places a ranking leaves out for want of a figure (Bilbao, without a growth figure)."""
    if len(names) > 3:
        return tr(f"{len(names)} sin dato", f"{len(names)} without a figure")
    return tr("sin dato de {p}", "no figure for {p}").format(p=and_list(names))


MAP_SITES = tr("centrales del mapa por encima del umbral de su tipo, no la potencia instalada total",
               "the map's plants above the size threshold of their type, not the total installed capacity")
OSM_MILITARY = tr("zonas militares de OpenStreetMap: Defensa no publica una lista de sus instalaciones",
                  "OpenStreetMap's military areas: the Ministry of Defence publishes no list of its sites")
ON_MAP = (r"\bmapa\b", r"\bmap('s)?\b")
# «Sol y reloj», which web/js/ext/sun adds in the browser where the page enables it (countries.es Page.sunset): not in
# lenses.json, but a line may carry its button (spain_consejeros BROWSER_LENSES).
SUN_LENS = "atardecer"
BROWSER_LENSES = frozenset({SUN_LENS})
HEX_FINE = tr("valor del hexágono como lo pinta el mapa", "the hex's value as the map paints it")
CLOCK_LEAD = tr("minutos que la hora oficial de invierno va por delante de la hora solar media en el centro del "
                "hexágono, cuatro por grado de longitud; el Sol verdadero se adelanta o se retrasa hasta unos 16 "
                "minutos a lo largo del año (la ecuación del tiempo)",
                "minutes by which official winter time runs ahead of mean solar time at the hex's centre, four per "
                "degree of longitude; the true sun runs up to about 16 minutes ahead or behind over the year (the "
                "equation of time)")
# Jorge Juan's button opens «Sol y reloj» on the solar noon of 25 December, winter time and a day when the true sun is
# within a minute of the mean one, so the hex of his line shows its lead on the clock: 13:37 on the Costa da Morte.
CLOCK_LEAD_VIEW = {"sol": "mediodia", "dia": "2026-12-25"}
# «Un día en España» (spain_un_dia): Spain's midday meal against the clock change, said only when its summer and winter
# centres round to the same ten minutes; the line's button opens the lens on its view «La comida y el sol».
UN_DIA_LENS = "un_dia"
UN_DIA_SUN_VIEW = {"rutina_ver": "sol"}


def _lunch_clock(I) -> float | None:
    lunch = I.un_dia["lunch"]["ES"]
    summer, winter = lunch["summer"]["centre"], lunch["winter"]["centre"]
    return summer if round(summer / 10) == round(winter / 10) else None


def _lunch_caveat(I) -> Text:
    lunch = I.un_dia["lunch"]["ES"]
    return tr("hora media de las franjas de diez minutos en que se come de 12:00 a 17:00 en los diarios de {wave}: "
              "{summer} de abril a septiembre de 2010, con horario de verano, y {winter} de enero a marzo, con el de "
              "invierno",
              "mean time of the ten-minute slots spent eating from 12:00 to 17:00 in the {wave} diaries: {summer} from "
              "April to September 2010, on summer time, and {winter} from January to March, on winter time").format(
        wave=I.un_dia["wave"], summer=clock_text(lunch["summer"]["centre"]), winter=clock_text(lunch["winter"]["centre"]))


METRO_AREAS = tr("áreas urbanas de 250.000 habitantes o más", "urban areas of 250,000 residents or more")
RENT = tr("alquiler mensual mediano declarado en el IRPF", "median monthly rent declared for income tax")
RENT_BURDEN = tr("alquiler anual entre la renta media del hogar", "yearly rent over mean household income")
IRPF_RETURN = tr("cuota líquida media por declaración", "mean tax due per return")
CIEN = tr("de cada 100 € que gastan (capítulos 1 a 9) los ayuntamientos con liquidación",
          "of every €100 spent (chapters 1 to 9) by the town halls that filed their accounts")
CATHEDRALS = tr("catedrales y concatedrales de Wikidata fuera de un sitio del Patrimonio Mundial",
                "cathedrals and co-cathedrals in Wikidata outside a World Heritage site")
# infrastructure.json keeps the US file's short tons (spain_infrastructure.py); the panel shows them in tonnes.
SHORT_TON = 0.90718474
METRO_MIN = 250000  # urban areas compared by a share: those of 250.000 residents or more, as the advisor panels do
# Yields that spain.py shares out below the level its source publishes (Science: INE gives R&D staff by autonomous
# community only, spread over provinces and areas by their J + M workers). A voice never reads them: a line would give
# spainciv's estimate as a figure the source measured.
APPORTIONED = ("science",)


def _olive_oil_rows(I) -> list[Row]:
    """The oil made by the provinces SIMO reports on their own (aceite.json, spain_aceite.py): a province in a SIMO
    group or with no registered mill has no figure of its own and is left out, not given 0."""
    doc, out = I.aceite, []
    for i, s in enumerate(I.states):
        k = doc["provinces"].get(s["fips"], {}).get("unit")
        if k is not None and not doc["units"][k]["grouped"]:
            out.append(Row(s["fips"], s["name"], doc["units"][k]["oil_t"], {"states": [i], "cell": I.state_cell[i]}))
    return out


def _olive_exported_rows(I) -> list[Row]:
    """The olive oil shipped abroad from every province: the AEAT gives each its own, in a SIMO group or not."""
    provinces = I.aceite["provinces"]
    return [Row(s["fips"], s["name"], provinces[s["fips"]]["exported_t"], {"states": [i], "cell": I.state_cell[i]})
            for i, s in enumerate(I.states) if s["fips"] in provinces]


def _month(iso: str, lang: str) -> str:
    """«2024-10» → «octubre de 2024» / «October 2024»."""
    year, month = (int(x) for x in iso.split("-"))
    return f"{MONTHS[month - 1]} de {year}" if lang == "es" else f"{EN_MONTHS[month - 1]} {year}"


def _olive_oil_caveat(I) -> Text:
    return tr("toneladas de aceite que hicieron las almazaras de la provincia en la campaña {c}, de octubre a "
              "septiembre", "tonnes of oil made by the province's mills in the {c} campaign, October to "
              "September").format(c=I.aceite["campaign"])


def _olive_exported_caveat(I) -> Text:
    first, last = I.aceite["exports_window"]
    return tr("toneladas de aceite de oliva enviadas al extranjero, UE incluida, de {a} a {b}, desde su provincia de "
              "origen, donde se elaboró, envasó o refinó",
              "tonnes of olive oil shipped abroad, EU included, from {a} to {b}, from its province of origin, where "
              "it was made, bottled or refined").map(
        lambda text, lang: text.format(a=_month(first, lang), b=_month(last, lang)))


def _pmp(I, s) -> dict:
    return I.pmp["provinces"].get(s["fips"]) or {}


def _pmp_caveat(I) -> Text:
    return tr(f"ayuntamientos que pagan a sus proveedores en más de {I.pmp['limit']} días, de los que comunicaron pagos",
              f"town halls taking more than {I.pmp['limit']} days to pay their suppliers, of those that reported payments")


def _tren_coche(I, categories: set[int]) -> int | None:
    """The urban areas with a station (Madrid apart) whose hex the lens «¿Tren o coche?» puts in `categories`; None
    without tren_coche.json (an optional input: the line is skipped)."""
    d = I.tren_coche
    if d is None:
        return None
    return sum(1 for a in d["areas"] if a["cell"] != d["madrid"] and d["lens"]["values"][a["cell"]] in categories)


def _tren_coche_caveat(I) -> Text:
    d = I.tren_coche
    n, tie = sum(1 for a in d["areas"] if a["cell"] != d["madrid"]), d["params"]["tie_min"]
    return tr(f"de las {n} áreas urbanas con estación en su municipio, sin contar Madrid; el tren más rápido del día "
              f"frente al coche sin tráfico, con {tie} minutos o más de diferencia",
              f"of the {n} urban areas with a station in their municipality, Madrid apart; the fastest train of the day "
              f"against the car without traffic, {tie} minutes or more apart")


def _measures() -> dict[str, Measure]:
    nat = lambda f: (lambda I: f(I.nation["nation"]))  # noqa: E731
    jobs_spain = lambda s: nat(lambda n: _ratio(n["jobs"][s], n["employed"]))  # noqa: E731
    M = [Measure(f"prov.jobs.{s}", "province", "ine_censo_ocupados", "pct1", _province_rows(_jobs_share(s)),
                 national=jobs_spain(s)) for s in JOBS["province"]]
    M += [Measure(f"city.jobs.{s}", "urban_area", "ine_censo_ocupados", "pct1", _city_rows(_jobs_share(s), METRO_MIN),
                  national=jobs_spain(s), caveat=METRO_AREAS) for s in JOBS["urban_area"]]
    M += [Measure(f"nat.jobs.{s}", "spain", "ine_censo_ocupados", "pct1", _spain(jobs_spain(s))) for s in JOBS["spain"]]
    growth_since = lambda I: I.nation["nation"]["growth_years"][0]  # noqa: E731
    M += [
        Measure("prov.population", "province", "ine_padron", "int", _province_rows(lambda I, s: s["population"])),
        Measure("city.population", "urban_area", "ine_padron", "int", _city_rows(lambda I, c: c["population"])),
        Measure("prov.growth", "province", "ine_padron", "signed1", _province_rows(lambda I, s: s["growth"]),
                national=nat(lambda n: n["growth"]), since=growth_since),
        Measure("city.growth", "urban_area", "ine_padron", "signed1", _city_rows(lambda I, c: c["growth"]),
                national=nat(lambda n: n["growth"]), since=growth_since),
        Measure("prov.gdp_pc", "province", "ine_pib", "eur", _province_rows(lambda I, s: _ratio(s["gdp"], s["population"])),
                higher_is="good", also=("ine_padron",),
                caveat=lambda I: tr(f"PIB de {I.nation['nation']['gdp_year']} entre la población del Padrón de {I.nation['year']}",
                                    f"GDP of {I.nation['nation']['gdp_year']} over the Padrón population of {I.nation['year']}")),
        Measure("prov.income", "province", "ine_adrh", "eur", _province_rows(lambda I, s: s["median_income"]),
                higher_is="good", national=nat(lambda n: n["median_income"]),
                caveat=tr("renta neta media por hogar", "mean net income per household")),
        Measure("prov.rent", "province", "serpavi", "eur", _province_rows(lambda I, s: s["median_rent"]),
                national=nat(lambda n: n["median_rent"]), caveat=RENT),
        Measure("city.rent", "urban_area", "serpavi", "eur", _city_rows(lambda I, c: c["median_rent"]), caveat=RENT),
        Measure("prov.rent_burden", "province", "serpavi", "pct1", _province_rows(lambda I, s: s["rent_burden"]),
                higher_is="bad", also=("ine_adrh",), caveat=RENT_BURDEN),
        Measure("prov.unemployment", "province", "ine_censo_actividad", "pct1",
                _province_rows(lambda I, s: s["unemployment"]), higher_is="bad"),
    ]
    # Shares of the province's land (CORINE): one decimal, so a small share is never written as 0 % (pct0 would).
    M += [Measure(f"prov.land.{c}", "province", "corine", "pct1", _province_rows(lambda I, s, c=c: s["land"].get(c)),
                  lens={"forest": "forest", "developed": "developed"}.get(c),
                  caveat=tr("proporción del suelo de la provincia", "share of the province's land"))
          for c in ("forest", "crop", "shrub", "developed")]
    # A province without a plant of a type on the map has 0 MW of it on the map.
    M += [Measure(f"prov.energy.{k}", "province", "power_plants_es", "int",
                  _province_rows(lambda I, s, k=k: ((s.get("energy") or {}).get("by_type") or {}).get(k, 0)),
                  caveat=MAP_SITES, must_say=ON_MAP, lens="renewables_mw" if k in ("wind", "solar") else None)
          for k in ("wind", "solar", "hydro", "nuclear")]
    M += [
        Measure("nat.plants.wind", "spain", "power_plants_es", "int",
                _spain(lambda I: I.resources["summary"]["national"]["wind"]["count"]), caveat=MAP_SITES, must_say=ON_MAP),
        Measure("nat.mines.tungsten", "spain", "igme_minas", "int",
                _spain(lambda I: sum(1 for x in I.resources["items"] if x["type"] == "tungsten")),
                caveat=tr("minas en activo que recoge la Estadística Minera", "working mines in the Estadística Minera")),
        Measure("hex.solar_ghi", "hex", "", "int", _hex_rows("solar_ghi"), lens="solar_ghi", caveat=HEX_FINE,
                higher_is="good", year=NO_YEAR),  # PVGIS gives the mean of 2005-2023
    ]
    M += [Measure(f"hex.{lens}", "hex", "", "pct1", _hex_rows(lens), lens=lens, caveat=HEX_FINE) for lens in ("forest", "developed")]
    M += [Measure("hex.clock_lead", "hex", "hora_oficial", "min1", _clock_rows, lens=SUN_LENS, caveat=CLOCK_LEAD,
                  year=NO_YEAR, open=CLOCK_LEAD_VIEW)]
    M += [Measure("nat.lunch_clock", "spain", "ine_eet", "clock", _spain(_lunch_clock), lens=UN_DIA_LENS,
                  caveat=_lunch_caveat, year=NO_YEAR, open=UN_DIA_SUN_VIEW)]
    M += [Measure(f"nat.lens.{lens}", "spain", "", fmt, _spain(lambda I, l=lens: I.lens[l]["national"]), lens=lens,
                  caveat=_lens_caveat(lens)) for lens, fmt in NATIONAL_LENSES]
    M += [
        Measure("prov.irpf", "province", "aeat_irpf_municipios", "eur", _province_rows(_irpf("per_return")), lens="irpf",
                note=FORAL_IRPF, caveat=IRPF_RETURN),
        Measure("prov.irpf_share", "province", "aeat_irpf_municipios", "pct1", _province_rows(_irpf("share")),
                lens="irpf_share", note=FORAL_IRPF,
                caveat=tr("cuota líquida entre la renta bruta declarada", "tax due over declared gross income")),
        Measure("prov.spending", "province", "conprel_liquidaciones", "eur", _province_rows(_budget("spending")),
                lens="municipal_spending", note=_no_budgets,
                caveat=tr("gasto liquidado de los ayuntamientos por habitante de los que informan",
                          "town hall spending per inhabitant of those that report")),
        Measure("prov.taxes", "province", "conprel_liquidaciones", "eur", _province_rows(_budget("taxes")),
                lens="municipal_taxes", note=_no_budgets,
                caveat=tr("impuestos, tasas y precios públicos de los ayuntamientos por habitante de los que informan",
                          "town hall taxes, fees and charges per inhabitant of those that report")),
        # euros of every 100 in hacienda.json (spain_cien.figures), said as a share
        *[Measure(f"prov.cien.gasto.{k}", "province", "conprel_liquidaciones", "pct1",
                  _province_rows(lambda I, s, k=k: _ratio(_budgets(I, s)["cien"]["gasto"].get(k), 100)),
                  note=_no_budgets, caveat=CIEN)
          for k in ("social", "seguridad")],
        Measure("prov.budgets_reporting", "province", "conprel_liquidaciones", "pct1",
                _province_rows(lambda I, s: _ratio(_budgets(I, s)["reporting"], _budgets(I, s)["municipalities"])
                               if _budgets(I, s)["residents_reporting"] else None),
                higher_is="good", note=_no_budgets,
                caveat=tr("ayuntamientos con la liquidación de su presupuesto en la estadística, de todos los de la provincia",
                          "town halls with their budget outturn in the statistic, of all those in the province")),
        Measure("prov.pmp_over", "province", "pmp_entidades_locales", "pct1",
                _province_rows(lambda I, s: _ratio(_pmp(I, s).get("over_limit"),
                                                   (_pmp(I, s).get("reporting") or 0) - (_pmp(I, s).get("no_operations") or 0))),
                higher_is="bad", caveat=_pmp_caveat),
        Measure("prov.pmp_missing", "province", "pmp_entidades_locales", "pct1",
                _province_rows(lambda I, s: _ratio((_pmp(I, s).get("municipalities") or 0) - (_pmp(I, s).get("reporting") or 0),
                                                   _pmp(I, s).get("municipalities"))),
                higher_is="bad",
                caveat=tr("ayuntamientos sin su último periodo medio de pago, de todos los de la provincia",
                          "town halls without their latest average payment period, of all those in the province")),
        Measure("prov.mil.installations", "province", "osm_militar", "int",
                _province_rows(lambda I, s: (I.military["states"].get(s["abbr"]) or {}).get("installations", 0)),
                caveat=OSM_MILITARY),
        Measure("prov.mil.area", "province", "osm_militar", "dec1",
                _province_rows(lambda I, s: (I.military["states"].get(s["abbr"]) or {}).get("area_km2", 0)),
                caveat=OSM_MILITARY),
        *[Measure(f"nat.mil.{c}", "spain", "osm_militar", "int",
                  _spain(lambda I, c=c: I.military["national"]["by_component"].get(c)), caveat=OSM_MILITARY)
          for c in ("army", "navy", "air_force")],
        Measure("site.range", "site", "osm_militar", "int", _site_rows(lambda I: I.military["ranges"], lambda x: x["area_km2"]),
                caveat=OSM_MILITARY, gender="m"),
        Measure("site.port", "site", "puertos_estado", "mt",
                _site_rows(lambda I: I.infra["ports"], lambda x: x["tons"] * SHORT_TON), gender="f",
                caveat=tr("toneladas de mercancías de cada Autoridad Portuaria", "tonnes of goods of each Port Authority")),
        Measure("nat.ports", "spain", "puertos_estado", "mt",
                _spain(lambda I: sum(p["tons"] for p in I.infra["ports"]) * SHORT_TON),
                caveat=tr("toneladas de mercancías de las 28 Autoridades Portuarias", "tonnes of goods of the 28 Port Authorities")),
        Measure("nat.airports", "spain", "aena_airports", "int",
                _spain(lambda I: sum(a["enplanements"] for a in I.infra["airports"]))),
        # «¿Tren o coche?» (E416): the train first by 15 minutes or more (categories 0-1), the car (3-4).
        Measure("nat.tren_gana", "spain", "horarios_tren", "int", _spain(lambda I: _tren_coche(I, {0, 1})),
                also=("osm_carreteras",), caveat=_tren_coche_caveat),
        Measure("nat.coche_gana", "spain", "horarios_tren", "int", _spain(lambda I: _tren_coche(I, {3, 4})),
                also=("osm_carreteras",), caveat=_tren_coche_caveat),
        Measure("route.trade", "route", "eptmc", "mtons", lambda I: I.routes(), gender="m",
                caveat=tr("los dos sentidos, en camiones pesados matriculados en España",
                          "both directions, in heavy lorries registered in Spain")),
        Measure("site.park", "site", "oapn_parques", "int",
                _site_rows(lambda I: [w for w in I.wonders["wonders"] if w["rule"] == "national_park"],
                           lambda x: x["metrics"]["visits"]), gender="m",
                year=lambda I: I.wonders["national"]["park_visits_year"]),
        Measure("prov.cathedrals", "province", "wikidata_es", "int",
                _province_rows(lambda I, s: sum(1 for w in I.wonders["wonders"]
                                                if w["rule"] == "cathedral" and w["state"] == s["abbr"])),
                caveat=CATHEDRALS,
                must_say=(r"fuera de los sitios del Patrimonio Mundial", r"outside the World Heritage sites")),
        Measure("site.university", "site", "siiu_universidades", "int",
                _site_rows(lambda I: [w for w in I.wonders["wonders"] if w["rule"] == "great_university"],
                           lambda x: x["metrics"]["students"]), gender="f",
                caveat=tr("estudiantes de grado, máster y doctorado en el curso 2024-2025",
                          "bachelor's, master's and doctoral students in the 2024-2025 year")),
        *[Measure(f"prov.suelo_{k}", "province", "siu_clases_suelo", "pct1",
                  _province_rows(lambda I, s, k=k: ((I.clasif["provinces"].get(s["fips"]) or {}).get("shares") or {}).get(k)),
                  lens=f"suelo_{k}",
                  caveat=tr("de la superficie de los municipios con plan en el servicio",
                            "of the area of the municipalities with a plan in the service"))
          for k in ("urbano", "urbanizable")],
        Measure("prov.olive_oil", "province", "simo_aceite", "t", _olive_oil_rows, lens="aceite_cadena",
                caveat=_olive_oil_caveat, year=NO_YEAR),
        Measure("prov.olive_exported", "province", "aeat_comercio_exterior_territorial", "t", _olive_exported_rows,
                lens="aceite_cadena", caveat=_olive_exported_caveat, year=NO_YEAR),
    ]
    return {m.id: m for m in M}


MEASURES = _measures()

# Measures a voice never uses (E350): stigma, identity, politics, and figures the page rewrites at runtime.
DENY = ("crime", "foreign_born", "religious_weddings", "elecciones", "participacion", "fragmentacion", "apellido",
        "affiliates", "registered_unemployment", "municipal_debt", "poverty", "debt_years")
DENY_EXCEPT_NATIONAL = ("municipal_debt", "debt_years")


def denied(measure_id: str, op: str) -> bool:
    """A measure the voices never use; municipal debt only as Spain's figure."""
    parts = re.split(r"[.]", measure_id)
    for d in DENY:
        if any(p.startswith(d) for p in parts):
            return not (d in DENY_EXCEPT_NATIONAL and op == "national")
    return False


def allowed_ops(m: Measure) -> set[str]:
    """The direction rule (E349): a measure where higher is bad never names its highest place, one where higher is good
    never its lowest; Spain's figure is always allowed."""
    if m.level == "spain":
        return {"national"}
    return {"bad": {"min", "rank"}, "good": {"max", "rank"}}.get(m.higher_is, {"max", "min", "rank"})


# --- formatting -----------------------------------------------------------------------------------------------------


def fmt_value(fmt: str, v: float) -> Text:
    """A figure as a line writes it in each language."""
    def one(lang):
        if fmt == "int":
            return num(round(v), None, lang)
        if fmt in ("pct0", "pct1"):
            return pct(v, int(fmt[-1]), lang)
        if fmt == "signed1":
            body = pct(abs(v), 1, lang)
            return ("+" if v > 0 else "−" if v < 0 else "") + body
        if fmt == "eur":
            n = num(round(v), None, lang)
            return f"€{n}" if lang == "en" else f"{n} €"
        if fmt in ("dec1", "dec2"):
            return num(v, int(fmt[-1]), lang)
        if fmt in ("mtons", "mt"):  # thousands of tonnes, tonnes → millions, one decimal, with the unit
            figure = num(v / (1000 if fmt == "mtons" else 1e6), 1, lang)
            return figure + (" millones de toneladas" if lang == "es" else " million tonnes")
        if fmt == "clock":  # minutes after midnight as a time of day, to the minute
            return clock_text(v)
        if fmt == "min1":  # minutes, one decimal, with their unit
            return f"{num(v, 1, lang)} min"
        if fmt == "t":  # tonnes, whole (a province's olive oil: 0,2 millions would hide it), with the unit
            return num(round(v), None, lang) + (" toneladas" if lang == "es" else " tonnes")
        raise ValueError(f"unknown format {fmt}")
    return tr(one("es"), one("en"))


def clock_text(minutes: float) -> str:
    """Minutes after midnight as "14:40", the same in both languages."""
    m = round(minutes) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def ordinal(n: int, lang: str, gender: str = "f") -> str:
    """3.ª / 3.º (es), 3rd (en): the fact's rank."""
    if lang == "es":
        return f"{n}.{'ª' if gender == 'f' else 'º'}"
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


ORDINAL_WORDS = {"es": {2: "segund", 3: "tercer", 4: "cuart", 5: "quint"},
                 "en": {2: "second", 3: "third", 4: "fourth", 5: "fifth"}}


def ordinal_words(n: int, lang: str, gender: str = "f") -> str:
    """segunda / segundo, tercera / tercer (es), second (en): the rank a line says, in words, so it is not a second
    number beside its figure (E370)."""
    stem = ORDINAL_WORDS[lang][n]
    if lang == "en":
        return stem
    return stem + ("a" if gender == "f" else "" if stem == "tercer" else "o")


def say_value(fmt: str, v: float, feminine: bool = False) -> Text:
    """A figure as a line says it (E370): rounded, with the word that keeps it true (game_copy.rounded): "casi el 20 %",
    "más de 28.000 euros", "unos 85 millones de toneladas", "ha bajado casi un 8 %". A count comes without its noun,
    which the line writes; euros and tonnes come with theirs."""
    def one(lang):
        if fmt == "int":
            return rounded(v, lang, feminine)
        if fmt in ("pct0", "pct1"):  # none: "ninguno de los ayuntamientos", before the verb
            return {"es": "ninguno", "en": "none"}[lang] if v == 0 else rounded_pct(v, lang)
        if fmt == "signed1":
            return rounded_change(v, lang)
        if fmt == "eur":
            return f"{rounded(v, lang)} euros"
        if fmt == "clock":  # a time of day, to ten minutes: what people say of a meal time
            return clock_text(round(v / 10) * 10)
        if fmt in ("dec1", "dec2", "min1"):  # minutes without their noun, which the line writes
            return rounded(v, lang, feminine)
        if fmt in ("mtons", "mt", "t"):  # thousands of tonnes, tonnes
            tonnes = v * 1000 if fmt == "mtons" else v
            figure = rounded(tonnes, lang, feminine=True)
            joint = " de " if lang == "es" and figure.endswith(("millón", "millones", "y medio")) else " "
            return figure + joint + ("toneladas" if lang == "es" else "tonnes")
        raise ValueError(f"unknown format {fmt}")
    return tr(one("es"), one("en"))


# compare_words: (lowest ratio, Spanish, English) from the top; the first band the ratio reaches is said.
COMPARE = ((4, "más del cuádruple que en el conjunto de España", "more than quadruple the figure for Spain as a whole"),
           (3, "más del triple que en el conjunto de España", "more than triple the figure for Spain as a whole"),
           (2, "más del doble que en el conjunto de España", "more than double the figure for Spain as a whole"),
           (1.8, "casi el doble que en el conjunto de España", "almost double the figure for Spain as a whole"),
           (1.1, "más que en el conjunto de España", "above the figure for Spain as a whole"),
           (0.9, "más o menos como en el conjunto de España", "about the same as Spain as a whole"),
           (0.55, "menos que en el conjunto de España", "below the figure for Spain as a whole"),
           (0.45, "más o menos la mitad que en el conjunto de España", "about half the figure for Spain as a whole"),
           (0, "menos de la mitad que en el conjunto de España", "less than half the figure for Spain as a whole"))


def compare_words(v: float, spain: float) -> Text:
    """How a place's figure stands against Spain's, in words and without a second number (E370): "más del doble que en
    el conjunto de España", "about the same as Spain as a whole". Only for two positive figures."""
    if not (v > 0 and spain > 0):
        raise ValueError(f"compare_words({v}, {spain}): only positive figures")
    r = v / spain
    _, es, en = next(band for band in COMPARE if r >= band[0])
    return tr(es, en)


# --- templates ------------------------------------------------------------------------------------------------------

SLOTS = {"lugar", "valor", "puesto", "desde", "otro_lugar", "comparación"}


@dataclass(frozen=True)
class Template:
    """A line in a character's voice: `text` with {slots}, bound to one measure and one operation (`op`: max, min,
    rank with `rank`, national). `vs` names a second place without a second figure (E370): "min" or "max" (the other
    end, {otro_lugar}) or "national" (how the figure stands against Spain's, {comparación}). `feminine`: the noun the
    figure counts is feminine («unas 600.000 personas»)."""
    text: Text
    measure: str
    op: str = "max"
    rank: int | None = None
    vs: str | None = None
    feminine: bool = False

    def slots(self, lang: str) -> set[str]:
        return set(re.findall(r"\{(\w+)\}", self.text[lang]))


def T(es: str, en: str, measure: str, op: str = "max", rank: int | None = None, vs: str | None = None,
      feminine: bool = False) -> Template:
    return Template(tr(es, en), measure, op, rank, vs, feminine)


def allowed_slots(t: Template, m: Measure) -> set[str]:
    out = {"valor"}
    if t.op != "national":
        out.add("lugar")
    if t.op == "rank":
        out.add("puesto")
    if m.since:
        out.add("desde")
    if t.vs in ("min", "max"):
        out.add("otro_lugar")
    if t.vs == "national":
        out.add("comparación")
    return out


def required_slots(t: Template) -> set[str]:
    out = {"valor"}
    if t.op != "national":
        out.add("lugar")
    if t.op == "rank":
        out.add("puesto")
    if t.vs in ("min", "max"):
        out.add("otro_lugar")
    if t.vs == "national":
        out.add("comparación")
    return out


# Words that judge a place or its people (E350, the E201 family), checked whole-word on templates and lines.
BANNED_ES = ("peor", "peores", "malo", "mala", "malos", "malas", "vergüenza", "vergonzoso", "vergonzosa", "atrasado",
             "atrasada", "atrasados", "atrasadas", "atraso", "paleto", "paleta", "paletos", "cateto", "cateta", "catetos",
             "pueblerino", "pueblerina", "vaciada", "vaciadas", "guiri", "guiris", "solterón", "solterona", "devoto",
             "devota", "devotos", "pobretón", "miserable", "miserables", "tonto", "tontos", "idiota", "imbécil", "inútil",
             "vago", "vagos", "gandul", "fracaso", "fracasado", "decadente", "decadencia", "abandonado", "abandonada")
BANNED_EN = ("worst", "bad", "badly", "shame", "shameful", "shameless", "backward", "backwards", "hick", "hicks",
             "poorest", "yokel", "bumpkin", "losers", "loser", "failure", "failed", "lazy", "idiot", "stupid", "useless",
             "decline", "declining", "decadent", "abandoned", "devout", "spinster", "miserable")
POLITICS = ("PSOE", "PP", "Vox", "Podemos", "Sumar", "ERC", "Junts", "PNV", "Bildu", "Ciudadanos", "Partido Popular",
            "Gobierno", "government", "procés", "Teruel Existe", "España Vaciada", "Empty Spain", "socialista", "franquista",
            "independentista", "separatista", "nacionalista")
QUOTE_MARKS = "«»“”\"„‘’"


def words_hit(text: str, words) -> list[str]:
    return [w for w in words if re.search(rf"(?<![\w]){re.escape(w)}(?![\w])", text, re.I if w.islower() else 0)]


def overlap5(a: str, b: str) -> str | None:
    """A run of 5 or more words that `a` shares with `b` (case and punctuation ignored), or None."""
    wa, wb = (re.findall(r"[^\W\d_]+", s.lower()) for s in (a, b))
    grams = {tuple(wb[i:i + 5]) for i in range(len(wb) - 4)}
    return next((" ".join(wa[i:i + 5]) for i in range(len(wa) - 4) if tuple(wa[i:i + 5]) in grams), None)


def template_problems(cid: str, t: Template, quote: tuple[str, str] | None) -> list[str]:
    """What breaks the rules in a template ([] when nothing): slots, banned words, politics, quotation marks, the
    5-word overlap with the character's own quote, denied measures and the direction rule."""
    bad = []
    m = MEASURES.get(t.measure)
    if m is None:
        return [f"{cid}: unknown measure {t.measure}"]
    es, en = t.slots("es"), t.slots("en")
    if es != en:
        bad.append(f"{cid}: slots differ between languages ({sorted(es ^ en)})")
    if unknown := (es | en) - allowed_slots(t, m):
        bad.append(f"{cid}: slots not allowed for {t.measure}/{t.op}: {sorted(unknown)}")
    if missing := required_slots(t) - es:
        bad.append(f"{cid}: missing slots {sorted(missing)}")
    if t.op not in allowed_ops(m) or (t.vs in ("min", "max") and t.vs not in allowed_ops(m)):
        bad.append(f"{cid}: {t.measure} ({m.higher_is}) does not allow {t.op}{'/' + t.vs if t.vs else ''}")
    if t.vs == "national" and not m.national:
        bad.append(f"{cid}: {t.measure} has no Spain figure to compare with")
    if t.op == "rank" and not (t.rank and 1 < t.rank <= max(ORDINAL_WORDS["es"])):
        bad.append(f"{cid}: rank needs a place after the first and one it can say in words")
    if denied(t.measure, t.op) or (m.lens and denied(m.lens, t.op)):
        bad.append(f"{cid}: {t.measure} is denied")
    for lang, pattern in zip(("es", "en"), m.must_say or ()):
        if not re.search(pattern, t.text[lang]):
            bad.append(f"{cid}: {t.measure} counts a part, and the {lang} line does not say which ({pattern})")
    for lang, words in (("es", BANNED_ES), ("en", BANNED_EN)):
        if hit := words_hit(t.text[lang], words):
            bad.append(f"{cid}: banned words in {lang}: {hit}")
        if hit := words_hit(t.text[lang], POLITICS):
            bad.append(f"{cid}: politics in {lang}: {hit}")
        if any(q in t.text[lang] for q in QUOTE_MARKS):
            bad.append(f"{cid}: quotation marks in {lang}")
        if quote and (run := overlap5(t.text[lang], quote[0 if lang == "es" else 1])):
            bad.append(f"{cid}: shares «{run}» with the real quote ({lang})")
    return bad


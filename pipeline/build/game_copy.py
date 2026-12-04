"""Game writing (DECISIONS A128, E364-E366 for the Unciv mod; A129, E368-E372 for the web's game texts): the helpers
that turn a figure into the one rounded, human number a game text may carry, the lines that state what a choice costs
and does, and the rules a text has to pass: popup_problems for the mod's popups (tests/test_unciv_copy.py),
web_problems for the web's expedition cards, advisor lines and requests, and headline_problems for the data news of
Novedades (tests/test_web_copy.py). The browser writes the expedition cards with web/js/approx.js, the same rounding
as `rounded` here, and tests/test_web_copy.py holds the two to the same output.

The rules, in short: a popup leads with the situation and carries at most one number, rounded and stated as
approximate ("casi nueve millones", "más o menos una de cada nueve"); no decimals, no "X de los Y", no unrounded
figure of four digits or more (years apart), no more than two regions named. The exact figures, their sources and the
method live in the Civilopedia, the mod's README and the jugar page. A choice's effects are game mechanics and stay
exact, in the choice's own lines (pay_text, gain_text), with the engine's lines hidden.

The web's rounding (`rounded`, `rounded_pct`, `rounded_change`) is the mod's with two changes: a round figure may be
WEB_TOLERANCE off, not ROUND_TOLERANCE (a card names one place and its exact figure sits a click away, so "casi 90
años" for 85,3 would read wrong), and a figure within NEAR of the real one says "unos"/"about" instead of "casi" or
"más de".

No build(): a helper of the Unciv builders, the advisors' lines, Novedades and pipeline/play.py.
"""

from __future__ import annotations

import math
import re

from ..core.lang import Text, num, tr
from ..sources.es.provinces import COMMUNITY_NAMES, COMMUNITY_SHORT_NAMES

# The number words a popup writes instead of digits (Spanish and English), and those the check counts.
WORDS = {
    "es": {2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez",
           11: "once", 12: "doce", 15: "quince", 20: "veinte", 30: "treinta", 40: "cuarenta", 50: "cincuenta",
           60: "sesenta", 70: "setenta", 80: "ochenta", 90: "noventa", 100: "cien", 1000: "mil"},
    "en": {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten",
           11: "eleven", 12: "twelve", 15: "fifteen", 20: "twenty", 30: "thirty", 40: "forty", 50: "fifty",
           60: "sixty", 70: "seventy", 80: "eighty", 90: "ninety", 100: "a hundred", 1000: "a thousand"},
}
SCALE_WORDS = {"es": ("mil", "millón", "millones", "cien", "ciento", "cientos"),
               "en": ("thousand", "million", "millions", "hundred", "hundreds")}
ONE_IN_TOLERANCE = 0.15  # one_in: "one in n" may be this far from the share, relative to it, or the build fails
ROUND_TOLERANCE = 0.10  # about: one significant digit when it is this close, else two
WEB_TOLERANCE = 0.05  # the same for the web's game texts (rounded)
NEAR = 0.01  # rounded: a round figure this close to the real one says "unos" / "about"
MAX_REGIONS = 2  # a popup names at most two regions
HALF = 0.05  # share_words: a share this close to a half (or below it) is said as a half


def about(x: float, tolerance: float = ROUND_TOLERANCE) -> int:
    """x rounded as people say it, a whole number: to one significant digit (30.4 → 30, 8,666,412 → 9,000,000), or to
    two when one is more than `tolerance` off (1,358,812 → 1,400,000; below ten, to the unit)."""
    if x <= 0:
        raise ValueError(f"about({x}): only positive figures")
    for digits in (1, 2):
        step = max(1, 10 ** (math.floor(math.log10(x)) - digits + 1))  # whole numbers only
        v = int(math.floor(x / step + 0.5) * step)  # half up, as web/js/approx.js (Math.round)
        if abs(v - x) <= tolerance * x:
            return v
    return v


def number_words(n: int, lang: str) -> str:
    """A round number as a popup writes it: in words when it has them ("treinta", "nueve millones", "a thousand"),
    else in digits as the language writes them ("1.400.000", "600,000")."""
    w = WORDS[lang]
    if n in w:
        return w[n]
    if n >= 1_000_000 and n % 1_000_000 == 500_000 and n // 1_000_000 in w | {1: ""}:
        m = n // 1_000_000  # "seis millones y medio", "six and a half million"
        if lang == "es":
            return "un millón y medio" if m == 1 else f"{w[m]} millones y medio"
        return "one and a half million" if m == 1 else f"{w[m]} and a half million"
    if n >= 1_000_000 and n % 1_000_000 == 0:
        m = n // 1_000_000
        if lang == "es":
            return "un millón" if m == 1 else f"{w.get(m, num(m, None, lang))} millones"
        return f"{'a' if m == 1 else w.get(m, num(m, None, lang))} million"
    if 1000 < n < 1_000_000 and n % 1000 == 0 and n // 1000 in w and n // 1000 < 100:
        k = w[n // 1000]
        return f"{k} mil" if lang == "es" else f"{k} thousand"
    return num(n, None, lang)


APPROX_WORDS = {"es": ("casi ", "más de "), "en": ("almost ", "over ")}
MILLION_WORDS = ("millón", "millones", "y medio")  # a figure in millions is masculine in Spanish
NEAR_WORDS = {"es": ("unos ", "unas "), "en": ("about ", "about ")}


def approx_word(v: float, x: float, lang: str, near: float = 0.0, feminine: bool = False) -> str:
    """The word that keeps a round figure v true of x: none when exact, "unos"/"unas"/"about" within `near` of it,
    else "casi"/"almost" when v is above x and "más de"/"over" when below."""
    if v == x:
        return ""
    if abs(v - x) <= near * x:
        return NEAR_WORDS[lang][feminine]
    return APPROX_WORDS[lang][v < x]


def approx(x: float, lang: str, tolerance: float = ROUND_TOLERANCE, near: float = 0.0, feminine: bool = False) -> str:
    """x rounded (about) with the word that keeps it true: "casi nueve millones" / "almost nine million" when the round
    figure is above x, "más de un millón" / "over a million" when below, "unos 37.000" / "about 37,000" within `near`
    of it (`feminine`: "unas"), the figure alone when exact."""
    v = about(x, tolerance)
    words = number_words(v, lang)
    feminine = feminine and not words.endswith(MILLION_WORDS)  # "unos 560 millones de toneladas"
    return approx_word(v, x, lang, near, feminine) + words


# Below this a figure is written with its first decimal ("0,9"); from it on, one that would round to "1,0" is said as a
# whole ("casi 1"). web/js/approx.js holds the same threshold.
ONE_DECIMAL_BELOW = 0.95


def rounded(x: float, lang: str, feminine: bool = False) -> str:
    """A figure as the web's game texts say it (A129): approx with WEB_TOLERANCE and NEAR ("más de 37.000", "unos
    21.000", "casi siete millones"). A figure below ONE_DECIMAL_BELOW is written with its first decimal, which is then
    essential."""
    if x == 0:
        return num(0, None, lang)
    if 0 < x < ONE_DECIMAL_BELOW:
        return num(round(x, 1), 1, lang)
    return approx(x, lang, WEB_TOLERANCE, NEAR, feminine)


PCT_WORDS = {"es": {"": "el {n} %", "casi ": "casi el {n} %", "más de ": "más del {n} %", "unos ": "cerca del {n} %"},
             "en": {"": "{n}%", "almost ": "almost {n}%", "over ": "over {n}%", "about ": "about {n}%"}}


def de_millions(text: str) -> str:
    """Spanish puts "de" between "millón"/"millones" and the noun it counts: "unos 320 millones de pasajeros"."""
    return re.sub(r"\b(millón y medio|millones y medio|millón|millones) (?!de\b|y\b)(?=[a-záéíóúñ])", r"\1 de ", text)


def rounded_pct(share: float, lang: str, tolerance: float = WEB_TOLERANCE) -> str:
    """A share (0.234) as a percentage the web's game texts say: "más del 23 %", "casi el 100 %", "cerca del 49 %",
    "el 15 %" in Spanish (with the article, so a template writes "{valor} de los ocupados"); "over 23%", "about 49%" in
    English. Below one per cent, with its first decimal ("el 0,8 %"). `tolerance`: how far the round figure may be
    from the share, relative to it (about)."""
    x = 100 * share
    if x == 0:
        return PCT_WORDS[lang][""].format(n=0)
    if 0 < x < ONE_DECIMAL_BELOW:
        return PCT_WORDS[lang][""].format(n=num(round(x, 1), 1, lang))
    v = about(x, tolerance)
    return PCT_WORDS[lang][approx_word(v, x, lang, NEAR).replace("unas ", "unos ")].format(n=num(v, None, lang))


def rounded_change(share: float, lang: str) -> str:
    """A signed change (0.123, -0.078) as a verb phrase: "ha subido más de un 12 %", "ha bajado casi un 8 %", "has grown
    by over 12%", "has fallen by almost 8%"; "no ha cambiado" / "has not changed" when it rounds to nothing."""
    x = abs(100 * share)
    if round(x, 1) == 0:
        return {"es": "no ha cambiado", "en": "has not changed"}[lang]
    v = about(x, WEB_TOLERANCE) if x >= 1 else round(x, 1)
    word = approx_word(v, x, lang, NEAR)
    figure = num(v, None if x >= 1 else 1, lang)
    if lang == "es":
        return f"ha {'subido' if share > 0 else 'bajado'} {word}un {figure} %".replace("unos un", "cerca de un")
    return f"has {'grown' if share > 0 else 'fallen'} by {word}{figure}%"


def share_words(p: float, lang: str, feminine: bool = True) -> str:
    """A share (above 0) as people say it: "casi la mitad" / "almost half" just under a half (within HALF), "la mitad"
    / "half", "algo más de la mitad" / "just over half" just above; else one_in when it is honest ("más o menos uno de
    cada tres"), else a percentage (rounded_pct: "más del 70 %")."""
    if abs(p - 0.5) <= HALF:
        key = "exact" if round(p, 3) == 0.5 else "below" if p < 0.5 else "above"
        return {"es": {"exact": "la mitad", "below": "casi la mitad", "above": "algo más de la mitad"},
                "en": {"exact": "half", "below": "almost half", "above": "just over half"}}[lang][key]
    try:
        return one_in(p, lang, feminine)
    except ValueError:
        return rounded_pct(p, lang)


def approx_text(x: float) -> Text:
    """approx in each language, for Text.format."""
    return tr(approx(x, "es"), approx(x, "en"))


def of_people(x: float, lang: str) -> str:
    """A population as a popup says it: "casi nueve millones de personas", "más de 300.000 personas", "almost nine
    million people"."""
    figure = approx(x, lang)
    if lang == "es":
        return f"{figure} {'de ' if figure.endswith(MILLION_WORDS) else ''}personas"
    return f"{figure} people"


def number_text(n: int) -> Text:
    """number_words in each language, for Text.format."""
    return tr(number_words(n, "es"), number_words(n, "en"))


def one_in_count(p: float) -> int:
    """The n of "one in n" for a share; fails when 1/n is more than ONE_IN_TOLERANCE off it: the sentence has to be
    rewritten."""
    if not 0 < p <= 0.5:
        raise ValueError(f"one_in({p}): only shares above 0 and up to a half")
    n = round(1 / p)
    if abs(1 / n - p) > ONE_IN_TOLERANCE * p:
        raise ValueError(f"one_in({p}): one in {n} is {1 / n:.3f}, too far from {p:.3f} to say it")
    return n


def one_in(p: float, lang: str, feminine: bool = True) -> str:
    """A share as "más o menos una de cada nueve" / "roughly one in nine" (`feminine`: "uno de cada" for a masculine
    noun). Fails when "one in n" is more than ONE_IN_TOLERANCE off the share: the sentence has to be rewritten."""
    count = number_words(one_in_count(p), lang)
    if lang == "es":
        return f"más o menos {'una' if feminine else 'uno'} de cada {count}"
    return f"roughly one in {count}"


def one_in_text(p: float, feminine: bool = True) -> Text:
    """one_in in each language, for Text.format."""
    return tr(one_in(p, "es", feminine), one_in(p, "en"))


# --- a choice's own lines: what it costs and what it gives, exact (the engine's lines are hidden) -----------------------

SPEED_NOTE = tr("a velocidad Normal; más en las partidas lentas y menos en las rápidas",
                "at Standard speed; more in slower games, less in faster ones")
PAY = {"Gold": tr("Pagas {n} de oro, una sola vez ({speed}).", "You pay {n} gold, once ({speed})."),
       "Culture": tr("Pagas {n} de cultura, una sola vez ({speed}).", "You pay {n} culture, once ({speed}).")}
GAIN = tr("Ganas {gold} de oro, una sola vez ({speed}).", "You get {gold} gold, once ({speed}).")


def pay_text(amount: int, stat: str = "Gold") -> Text:
    """The line of a choice that costs `amount` of `stat` (a key of PAY; times the game speed, which a mod's text
    cannot know)."""
    return PAY[stat].format(n=amount, speed=SPEED_NOTE)


def gain_text(gold: int) -> Text:
    """The line of a choice that gives `gold` (times the game speed)."""
    return GAIN.format(gold=gold, speed=SPEED_NOTE)


def gold_texts(prefix: str, golds, line) -> dict[str, Text]:
    """{prefix_<amount>: line(amount)} for each amount: the texts a feature adds to its summary so that its choices'
    price lines get their translation. Named for gold, its first use; any stat's amounts work (the drought's culture)."""
    return {f"{prefix}_{g}": line(g) for g in sorted(set(golds))}


# --- the check -----------------------------------------------------------------------------------------------------------

NUMBER = re.compile(r"\d{1,2}:\d{2}|\d[\d.,\u202f]*\d|\d")  # a time of day ("14:40") is one number
RUN_WORDS = {lang: {w.lower() for w in (*WORDS[lang].values(), *SCALE_WORDS[lang]) if " " not in w} for lang in WORDS}
RUN_JOINERS = {"y", "and"}  # "treinta y cinco", "a hundred and five": one number
REGION_NAMES = {code: {*COMMUNITY_NAMES[code].values(), *COMMUNITY_SHORT_NAMES[code].values()}
                for code in COMMUNITY_NAMES}  # a community in either language, in full or short
YEAR_BEFORE = {"es": ("en", "año", "desde", "hasta"), "en": ("in", "year", "since", "until")}
SLOP = {"es": (r"\bno es\b[^.;:]*,\s*(sino|es)\b", r"\bno solo\b[^.]*\bsino\b"),
        "en": (r"\bit'?s not\b[^.;:]*,\s*it'?s\b", r"\bnot just\b[^.]*\bbut\b")}


def popup_problems(text: str, lang: str) -> list[str]:
    """What breaks the popup rules in `text` (DECISIONS E364): more than one number, a decimal, an unrounded figure of
    four digits or more that is not a year, "X de los Y", more than MAX_REGIONS regions (a community named in either
    language, in full or short) or an AI-slop pattern. Empty when it passes."""
    out = []
    count = len(_number_runs(text, lang))
    if count > 1:
        out.append(f"{count} numbers")
    decimal = r"\d,\d" if lang == "es" else r"\d\.\d"
    thousands = "." if lang == "es" else ","
    for m in NUMBER.finditer(text):
        token = m.group()
        if re.search(decimal, token) and not (lang == "es" and re.fullmatch(r"\d{1,3}(\.\d{3})+", token)):
            out.append(f"a decimal: {token}")
            continue
        digits = token.replace(thousands, "").replace("\u202f", "")
        if not digits.isdigit() or len(digits) < 4:
            continue
        before = text[:m.start()].split()[-1:] or [""]
        if len(digits) == 4 and thousands not in token and before[0].lower() in YEAR_BEFORE[lang]:
            continue  # a year
        if len(digits.rstrip("0")) > 2:
            out.append(f"an unrounded figure: {token}")
    if re.search(r"\d+\s+(de los|de las)\s+\d+" if lang == "es" else r"\d+\s+of the\s+\d+", text):
        out.append("X of the Y")
    named = {code for code, ns in REGION_NAMES.items()
             if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text) for n in ns)}
    if len(named) > MAX_REGIONS:
        out.append(f"{len(named)} regions")
    out += [f"slop: {p}" for p in SLOP[lang] if re.search(p, text, re.IGNORECASE)]
    return out


def _number_runs(text: str, lang: str) -> list[str]:
    """The numbers of a text, each once: a run of digits and number words ("nueve millones", "9 millones", "1.400.000")
    is one number, and so is "seven and a half million" (rounded()'s own words); "un", "una", "one" and "a" are not
    numbers."""
    if lang == "en":
        text = re.sub(r"\band a half\b(?= million)", "", text)
    tokens = re.findall(rf"{NUMBER.pattern}|[^\W\d_]+|[^\w\s]", text)
    is_number = lambda t: t[0].isdigit() or t.lower() in RUN_WORDS[lang]
    runs, in_run = [], False
    for k, t in enumerate(tokens):
        if is_number(t):
            if not in_run:
                runs.append(t)
            in_run = True
        elif not (in_run and t.lower() in RUN_JOINERS and k + 1 < len(tokens) and is_number(tokens[k + 1])):
            in_run = False
    return runs


# --- the web's game texts (A129, E368-E372) ------------------------------------------------------------------------

# Phrases that name a unit or a definition, not a figure: they do not count as a text's number. A decade is a time, as
# a year is («los años setenta», «the 1970s»).
UNIT_PHRASES = {"es": (r"\bpor cada (?:mil|cien)\b", r"\b100 Mbps\b", r"\ba 100 m\b", r"\ba los 65\b",
                       r"\bde quince años o más\b", r"\bpor cada 100 km²",
                       r"\blos años (?:veinte|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|20[0-9]0)\b",
                       r"\bde 0 a 2 años\b", r"\bpor cada 100\.000 habitantes\b"),
                "en": (r"\b(?:per|for every|in every) (?:thousand|hundred)\b", r"\b100 Mbps\b", r"\bat 100 m\b", r"\b(?:at|reach) 65\b",
                       r"\baged fifteen or over\b", r"\bper 100 km²", r"\bthe (?:1[5-9]|20)[0-9]0s\b", r"\baged 0 to 2\b",
                       r"\bper 100,000 residents\b")}
YEAR_WORDS = {"es": ("en", "año", "desde", "hasta", "de", "del", "entre", "y", "a"),
              "en": ("in", "year", "since", "until", "of", "between", "and", "to", "from", "before", "after", "january",
                     "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
                     "december")}


def _years(span: str) -> re.Pattern:
    """A year or a span of two ("2016-2024") whose years match `span`."""
    return re.compile(rf"\b({span})(?:-(?:{span}))?\b")


YEAR = _years(r"1[5-9]\d\d|20\d\d")  # 1500-2099
LIFE_YEAR = _years(r"1[5-9]\d\d|2[01]\d\d")  # 1500-2199, for «Una vida» only: its deaths fall in the 2100s (A357)
CRITERIA = re.compile(r"\((?:i{1,3}|iv|vi{0,3}|ix|x)\)")
SPAIN_LINE = {"es": re.compile(r"\bEspaña: [\d−+-]"), "en": re.compile(r"\bSpain: [\d−+-]")}
# A share's change in points between one and ten keeps its first decimal («2,9 puntos»; DECISIONS E392): a whole point
# is up to a third of such a change, past the 5 % that A129 allows.
POINTS_AFTER = {"es": re.compile(r"\s+puntos?\b"), "en": re.compile(r"\s+points?\b")}
HEADLINE_NUMBERS = 2  # a Novedades headline: one figure and its comparison
HEADLINE_LENGTH = 110
HEADLINE_DIGITS = 5  # a headline's figure with this many significant digits or more is rounded


def _without_years_and_units(text: str, lang: str, years: re.Pattern = YEAR) -> str:
    """The text with its unit phrases, its years ("en 2025", "desde 2015", "2016-2024") and the number words of proper
    names (Tres Cantos, Dos Hermanas: capitalised, not opening a sentence) left out: none is the figure a game text
    carries."""
    for p in UNIT_PHRASES[lang]:
        text = re.sub(p, " ", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=[^\s.!?¿¡«“\"(])(\s+)([A-ZÁÉÍÓÚ]\w+)",
                  lambda m: m.group(1) + ("Name" if m.group(2).lower() in RUN_WORDS[lang] else m.group(2)), text)

    def year(m):
        before = text[:m.start()].split()[-1:] or [""]
        return " " if before[0].lower() in YEAR_WORDS[lang] or "-" in m.group() else m.group()
    return years.sub(year, text)


def _shared_problems(text: str, lang: str) -> list[str]:
    """"X de los Y", too many regions, AI-slop patterns, an exact «España: N» line and UNESCO criteria."""
    out = []
    if re.search(r"\d+\s+(de los|de las)\s+\d+" if lang == "es" else r"\d+\s+of the\s+\d+", text):
        out.append("X of the Y")
    named = {code for code, ns in REGION_NAMES.items()
             if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text) for n in ns)}
    if len(named) > MAX_REGIONS:
        out.append(f"{len(named)} regions")
    out += [f"slop: {p}" for p in SLOP[lang] if re.search(p, text, re.IGNORECASE)]
    if SPAIN_LINE[lang].search(text):
        out.append("an exact Spain line")
    if CRITERIA.search(text):
        out.append("a criteria list")
    return out


def web_problems(text: str, lang: str, years: re.Pattern = YEAR) -> list[str]:
    """What breaks the web's game-text rules in `text` (DECISIONS E368): an expedition card's sentence, an advisor's
    line, a request. At most one number (years and unit phrases such as "por cada mil" or "100 Mbps" apart; a time of
    day, to ten minutes, is one); no
    decimal, unless the figure is below one or a change in points below ten; no unrounded figure of three significant digits or more; no "X de los Y",
    more than MAX_REGIONS regions, exact «España: N» line, UNESCO criteria list or AI-slop pattern. Empty when it
    passes. `years`: what counts as a year (LIFE_YEAR for «Una vida»)."""
    plain = _without_years_and_units(text, lang, years)
    out = []
    count = len(_number_runs(plain, lang))
    if count > 1:
        out.append(f"{count} numbers")
    decimal, thousands = (r"\d,\d", ".") if lang == "es" else (r"\d\.\d", ",")
    for m in NUMBER.finditer(plain):
        token = m.group()
        if re.fullmatch(r"\d{1,2}:\d{2}", token):  # a time of day says itself to ten minutes ("hacia las 14:40")
            if not token.endswith("0"):
                out.append(f"an unrounded time: {token}")
            continue
        if lang == "es" and re.fullmatch(r"\d{1,3}(\.\d{3})+", token) or lang == "en" and re.fullmatch(r"\d{1,3}(,\d{3})+", token):
            digits = token.replace(thousands, "")
        elif re.search(decimal, token):
            points = float(token.replace(thousands, "").replace(",", ".")) < 10 and POINTS_AFTER[lang].match(plain, m.end())
            if not token.startswith("0") and not points:
                out.append(f"a decimal: {token}")
            continue
        else:
            digits = token
        if len(digits.rstrip("0")) > 2:
            out.append(f"an unrounded figure: {token}")
    return out + _shared_problems(text, lang)


def fold_problems(text: str, lang: str) -> list[str]:
    """What breaks the rules of a fold's text (the «Ficha» of a game tab, A129): the exact figures live there, so only
    the shared rules apply (no "X de los Y", too many regions, AI slop). Empty when it passes."""
    return _shared_problems(text, lang)


def headline_problems(text: str, lang: str) -> list[str]:
    """What breaks the rules of a Novedades headline (DECISIONS E372), looser than a game text's: at most
    HEADLINE_NUMBERS numbers (the figure and its comparison; years and unit phrases apart), decimals allowed, a figure
    of HEADLINE_DIGITS significant digits or more rounded, no list of three places or more, at most HEADLINE_LENGTH
    characters, and the shared rules (no "X de los Y", no AI slop)."""
    plain = _without_years_and_units(text, lang)
    out = []
    count = len(_number_runs(plain, lang))
    if count > HEADLINE_NUMBERS:
        out.append(f"{count} numbers")
    thousands = "." if lang == "es" else ","
    for m in NUMBER.finditer(plain):
        whole = re.split(r"[,.](?=\d{1,2}$)", m.group())[0].replace(thousands, "")
        if whole.isdigit() and len(whole.rstrip("0")) >= HEADLINE_DIGITS:
            out.append(f"an unrounded figure: {m.group()}")
    if len(re.findall(r"\([^)]*\d[^)]*\)", text)) >= 3:
        out.append("a list of places")
    if len(text) > HEADLINE_LENGTH:
        out.append(f"{len(text)} characters")
    return out + _shared_problems(text, lang)

"""Game writing for the Unciv mod (DECISIONS A128, E364-E366): the helpers that turn a figure into the one rounded,
human number a popup may carry, the lines that state what a choice costs and does, and the rules a popup's text has
to pass (popup_problems, which tests/test_unciv_copy.py runs on every event description and nation intro).

The rules, in short: a popup leads with the situation and carries at most one number, rounded and stated as
approximate ("casi nueve millones", "más o menos una de cada nueve"); no decimals, no "X de los Y", no unrounded
figure of four digits or more (years apart), no more than two regions named. The exact figures, their sources and the
method live in the Civilopedia, the mod's README and the jugar page. A choice's effects are game mechanics and stay
exact, in the choice's own lines (pay_text, gain_text), with the engine's lines hidden.

No build(): a helper of the Unciv builders and of pipeline/play.py.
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
MAX_REGIONS = 2  # a popup names at most two regions


def about(x: float) -> int:
    """x rounded as people say it, a whole number: to one significant digit (30.4 → 30, 8,666,412 → 9,000,000), or to
    two when one is more than ROUND_TOLERANCE off (1,358,812 → 1,400,000; below ten, to the unit)."""
    if x <= 0:
        raise ValueError(f"about({x}): only positive figures")
    for digits in (1, 2):
        step = max(1, 10 ** (math.floor(math.log10(x)) - digits + 1))  # whole numbers only
        v = int(round(x / step) * step)
        if abs(v - x) <= ROUND_TOLERANCE * x:
            return v
    return v


def number_words(n: int, lang: str) -> str:
    """A round number as a popup writes it: in words when it has them ("treinta", "nueve millones", "a thousand"),
    else in digits as the language writes them ("1.400.000", "600,000")."""
    w = WORDS[lang]
    if n in w:
        return w[n]
    if n >= 1_000_000 and n % 1_000_000 == 0:
        m = n // 1_000_000
        if lang == "es":
            return "un millón" if m == 1 else f"{w.get(m, num(m, None, lang))} millones"
        return f"{'a' if m == 1 else w.get(m, num(m, None, lang))} million"
    if 1000 < n < 1_000_000 and n % 1000 == 0 and n // 1000 in w and n // 1000 < 100:
        k = w[n // 1000]
        return f"{k} mil" if lang == "es" else f"{k} thousand"
    return num(n, None, lang)


def approx(x: float, lang: str) -> str:
    """x rounded (about) with the word that keeps it true: "casi nueve millones" / "almost nine million" when the round
    figure is above x, "más de un millón" / "over a million" when below, the figure alone when exact."""
    v = about(x)
    word = "" if v == x else {"es": ("casi ", "más de "), "en": ("almost ", "over ")}[lang][v < x]
    return word + number_words(v, lang)


def approx_text(x: float) -> Text:
    """approx in each language, for Text.format."""
    return tr(approx(x, "es"), approx(x, "en"))


def of_people(x: float, lang: str) -> str:
    """A population as a popup says it: "casi nueve millones de personas", "más de 300.000 personas", "almost nine
    million people"."""
    figure = approx(x, lang)
    if lang == "es":
        return f"{figure} {'de ' if figure.endswith(('millón', 'millones')) else ''}personas"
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
PAY = tr("Pagas {gold} de oro, una sola vez ({speed}).", "You pay {gold} gold, once ({speed}).")
GAIN = tr("Ganas {gold} de oro, una sola vez ({speed}).", "You get {gold} gold, once ({speed}).")


def pay_text(gold: int) -> Text:
    """The line of a choice that costs `gold` (times the game speed, which a mod's text cannot know)."""
    return PAY.format(gold=gold, speed=SPEED_NOTE)


def gain_text(gold: int) -> Text:
    """The line of a choice that gives `gold` (times the game speed)."""
    return GAIN.format(gold=gold, speed=SPEED_NOTE)


def gold_texts(prefix: str, golds, line) -> dict[str, Text]:
    """{prefix_<gold>: line(gold)} for each amount: the texts a feature adds to its summary so that its choices' gold
    lines get their translation."""
    return {f"{prefix}_{g}": line(g) for g in sorted(set(golds))}


# --- the check -----------------------------------------------------------------------------------------------------------

NUMBER = re.compile(r"\d[\d.,\u202f]*\d|\d")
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
    is one number; "un", "una", "one" and "a" are not numbers."""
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

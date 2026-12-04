"""What's new in the data (novedades.json): what changed in the latest release of each source that publishes on a
schedule, against the release before it that the publisher compares it with (DECISIONS E200, E201).

Every source here keeps that previous period in the file the build already reads (DECISIONS F76), so the feed is the
difference between two periods of one download, never between two of our builds: a rebuild from the cache gives the
same bytes, and there is no build date in the file.

* **Comparisons** are the publisher's own: the week before (reservoirs), the same month or quarter a year earlier
  (tourist dwellings, appraised value), the year before (everything yearly). A source without its previous period gives
  no item, and check() says so.
* **Rankings**: counts by absolute change, with the % beside it, so a province of a few hundred dwellings does not lead;
  prices and shares by their change in % or points. Ties go by name.
* **Wording**: fixed templates. A change that rounds to zero at the decimals shown says "igual que" / "the same as".
  Numbers go in through Text.format, so each language writes its own. The headline carries one figure, rounded when
  it has five significant digits or more (game_copy.rounded: "unos 320 millones de pasajeros"), and its comparison in
  one clause, without the dates the period line above it already gives; the exact figures go in the first line
  (DECISIONS E372, game_copy.headline_problems).
* **Ids and dates**: `<kind>-<period>`; `date` is the end of the period the data describe (a week's Tuesday, the last
  day of a month or quarter, 1 January for the Padrón, 31 December for a year). The feed is newest first.

Each kind is one function of the loaded data that returns an item or None.
"""

from __future__ import annotations

import json
import re
from calendar import monthrange
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Num, Text, join_texts, num, pct
from ..core.names import name_key
from ..core.store import load_interim, load_web, read_web, write_web
from ..countries import active
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES
from .game_copy import MILLION_WORDS, rounded, share_words
from .spain_aguas import NAMES as AGUAS_NAMES
from .spain_daily import burnt_cells
from ..sources.es.miteco_escasez import memoria_totals
from .spain_escasez import counts, printed
from .spain_fiesta import municipality_cells
from .spain_nombres import DEFAULT_SEX as NOMBRES_SEX, leader as nombres_leader
from .texts_es import EN_MONTHS, MONTHS, date_text, month_year

FILE = "novedades"
REQUIRES = ["_world", "siane", "ine_padron", "ine_viviendas_turisticas", "mivau_valor_tasado", "effis_incendios",
            "ine_pib", "cobertura_banda_ancha", "puertos_estado", "sisle_listas_espera", "world.json", "states.json",
            "nation.json", "embalses.json", "infrastructure.json", "lenses.json", "aguas.json",
            "escasez.json", "ine_nombres_nacidos"]
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

KINDS = ["embalses", "viviendas_turisticas", "valor_tasado", "padron", "incendios", "banda_ancha", "aeropuertos",
         "puertos", "pib", "listas_espera", "aguas_bano", "escasez", "nombres"]
SOURCE = {"embalses": "boletin_hidrologico", "viviendas_turisticas": "ine_viviendas_turisticas",
          "valor_tasado": "mivau_valor_tasado", "padron": "ine_padron", "incendios": "effis_incendios",
          "banda_ancha": "cobertura_banda_ancha", "aeropuertos": "aena_airports", "puertos": "puertos_estado",
          "pib": "ine_pib", "listas_espera": "sisle_listas_espera", "aguas_bano": "sanidad_aguas_bano",
          "escasez": "miteco_escasez", "nombres": "ine_nombres_nacidos"}
# Lenses an item opens whose data file is not named after them: one an extension adds in the browser (not in
# lenses.json), with the data file that makes the extension install, or one whose panel loads a file of its own.
EXTENSION_LENSES = {"aguas_bano": "aguas.json", "nombre_bebes": "nombres_bebes.json"}
TOP = 3  # names in a "most" line
MIN_LIST = 5000  # a community moves the waiting-list item only with at least this many surgical patients (E295)
MINUS = "−"
ROUND_FROM = 10_000  # a headline's count with five digits or more is rounded (game_copy.HEADLINE_DIGITS)


# --- words and numbers ------------------------------------------------------------------------------------------

class Phrase(Text):
    """A template in both languages whose format() writes a plain int as it is, so a year reads 2025 in English too
    (Text.format would write 2,025); a number to write as a number goes in as Num."""

    def format(self, **values) -> Text:
        return Text.format(self, **{k: str(v) if type(v) is int else v for k, v in values.items()})


def tr(es: str, en: str) -> Phrase:
    return Phrase(es=es, en=en)


def sign(x: float, decimals: int = 0) -> str:
    """'+' or '−' for x as shown at `decimals`, '' when it rounds to zero."""
    r = round(x, decimals)
    return "" if r == 0 else "+" if r > 0 else MINUS


def signed(x: float, decimals: int = 0) -> Text:
    """x with its sign, as each language writes the number: '+4,8' / '+4.8', '−5124', '0'."""
    return Text(**{lang: sign(x, decimals) + num(abs(round(x, decimals)), decimals, lang) for lang in ("es", "en")})


def pct_of(x: float, decimals: int = 1) -> Text:
    """x per cent: '58,6 %' / '58.6%'."""
    return Text(**{lang: pct(x / 100, decimals, lang) for lang in ("es", "en")})


def signed_pct(x: float, decimals: int = 1) -> Text:
    """A signed change in per cent: '+10,7 %' / '+10.7%'."""
    return signed(x, decimals).map(lambda s, lang: s + (" %" if lang == "es" else "%"))


def points(x: float, decimals: int = 1) -> Text:
    """A signed change in percentage points: '+1,6 puntos' / '+1.6 points'."""
    one = round(abs(x), decimals) == 1
    return signed(x, decimals).map(lambda s, lang: f"{s} {'punto' if one else 'puntos'}" if lang == "es"
                                   else f"{s} {'point' if one else 'points'}")


def change(x: float, decimals: int, more: Text, less: Text, same: Text, **values) -> Text:
    """`more`, `less` or `same` as x rounds at `decimals`, filled with {d} = |x| and `values`."""
    r = round(x, decimals)
    text = more if r > 0 else less if r < 0 else same
    return text.format(d=Num(abs(r), decimals), **values)


def pct_change(now: float, before: float, vs: Text) -> Text:
    """'un 10,7 % menos que {vs}' / 'down 10.7% from {vs}', the change of now over before in %."""
    return change(100 * (now / before - 1), 1, tr("un {d} % más que {vs}", "up {d}% from {vs}"),
                  tr("un {d} % menos que {vs}", "down {d}% from {vs}"), tr("igual que {vs}", "the same as {vs}"), vs=vs)


def pp_change(now: float, before: float, vs: Text) -> Text:
    """'1,6 puntos más que {vs}' / '1.6 points up from {vs}', the change in percentage points."""
    d = now - before
    unit = tr("punto", "point") if round(abs(d), 1) == 1 else tr("puntos", "points")
    return change(d, 1, tr("{d} {unit} más que {vs}", "{d} {unit} up from {vs}"),
                  tr("{d} {unit} menos que {vs}", "{d} {unit} down from {vs}"), tr("igual que {vs}", "the same as {vs}"),
                  vs=vs, unit=unit)


def about_count(x: float, noun: Text | None = None, feminine: bool = False) -> Text:
    """A count as a headline says it: from ROUND_FROM on, rounded (game_copy.rounded): "unos 320 millones de
    pasajeros", "about 320 million passengers"; below it, whole ("900 viviendas")."""
    def one(lang):
        figure = num(round(x), None, lang) if x < ROUND_FROM else rounded(x, lang, feminine)
        if noun is None:
            return figure
        joint = " de " if lang == "es" and figure.endswith(MILLION_WORDS) else " "
        return f"{figure}{joint}{noun[lang]}"
    return Text(es=one("es"), en=one("en"))


def day(iso: str) -> Text:
    """'2026-11-24' → '24 de noviembre de 2026' / '24 November 2026', as the reservoirs panel writes it."""
    return date_text(date.fromisoformat(iso))


def capital(t: Text) -> Text:
    return t.map(lambda s, _: s[:1].upper() + s[1:])


def quarter_name(year: int, q: int) -> Text:
    return tr(f"{q}.º trimestre de {year}", f"Q{q} {year}")


def month_end(year: int, month: int) -> str:
    return date(year, month, monthrange(year, month)[1]).isoformat()


def ranked(changes: dict, key, n: int = TOP, reverse: bool = True) -> list:
    """The n entries of {name: value} with the highest key(value) (lowest with reverse=False), ties by name."""
    return sorted(changes, key=lambda k: ((-key(changes[k])) if reverse else key(changes[k]), k))[:n]


def item(kind: str, date_: str, previous: str, period: Text, title: Text, lines: list[dict], values: dict,
         period_id: str, **extra) -> dict:
    """A feed item (docs/DATA_CONTRACTS.md, novedades.json); `extra` adds cells, states, lens, open, tag."""
    out = {"id": f"{kind}-{period_id}", "kind": kind, "source": SOURCE[kind], "date": date_, "previous_date": previous,
           "period": period, "title": title, "lines": lines}
    out.update({k: v for k, v in extra.items() if v not in (None, [], {})})
    out["values"] = values
    return out


def line(text: Text, places: list[str] | None = None, cells: list[int] | None = None,
         states: list[int] | None = None) -> dict:
    """A detail line: its text and where a click flies (hexes or provinces). `places` are the proper names the line
    speaks of (a basin, a municipality, an airport), as their source writes them."""
    out = {"text": text}
    if places:
        out["places"] = places
    if cells:
        out["cells"] = sorted(set(cells))
    if states:
        out["states"] = sorted(set(states))
    return out


# --- the kinds --------------------------------------------------------------------------------------------------

def embalses(doc: dict | None) -> dict | None:
    """The peninsula's reservoirs in the last week against the week before (Σ basins, as the lens), a year before
    (the week 52 weeks earlier), and the basins that rose and fell the most in points."""
    if not doc or len(doc.get("dates", [])) < 2:
        return None
    dates, basins = doc["dates"], doc["basins"]
    i, j = len(dates) - 1, len(dates) - 2
    if date.fromisoformat(dates[i]) - date.fromisoformat(dates[j]) != timedelta(days=7):
        return None

    def spain(k):
        rows = [(b["actual"][k], b["capacity"][k]) for b in basins if b["actual"][k] is not None]
        actual, cap = sum(a for a, _ in rows), sum(c for _, c in rows)
        return actual, cap, 100 * actual / cap if cap else None

    def basin_pct(b, k):
        a, c = b["actual"][k], b["capacity"][k]
        return 100 * a / c if a is not None and c else None

    now, before = spain(i), spain(j)
    if now[2] is None or before[2] is None:
        return None
    year_ago = (date.fromisoformat(dates[i]) - timedelta(weeks=52)).isoformat()
    lines = [line(tr("{a} de {c} hm³ ({p}); la semana anterior, {b} hm³ ({q})",
                     "{a} of {c} hm³ ({p}); the week before, {b} hm³ ({q})").format(
        a=Num(now[0]), c=Num(now[1]), p=pct_of(now[2]), b=Num(before[0]), q=pct_of(before[2])))]
    if year_ago in dates and (ago := spain(dates.index(year_ago)))[2] is not None:
        lines.append(line(tr("Hace un año, {p} (semana del {d})", "A year earlier, {p} (week of {d})").format(
            p=pct_of(ago[2]), d=day(year_ago))))
    deltas = {b["name"]: (basin_pct(b, i) - basin_pct(b, j), basin_pct(b, i), b) for b in basins
              if basin_pct(b, i) is not None and basin_pct(b, j) is not None}
    for word, rev in ((tr("Más subió", "Rose most"), True), (tr("Más bajó", "Fell most"), False)):
        top = ranked(deltas, lambda v: round(v[0], 1), 1, rev)
        if top and (d := deltas[top[0]])[0] * (1 if rev else -1) > 0 and round(d[0], 1):
            lines.append(line(tr("{w}: {n}, {d} ({p})", "{w}: {n}, {d} ({p})").format(
                w=word, n=top[0], d=points(d[0]), p=pct_of(d[1])), places=[top[0]], cells=d[2]["cells"]))
    return item(
        "embalses", dates[i], dates[j],
        tr("Semana del {a} frente a la del {b}", "Week of {a} against the week of {b}").format(a=day(dates[i]), b=day(dates[j])),
        tr("Embalses peninsulares al {p}, {c}", "Peninsular reservoirs at {p}, {c}").format(
            p=pct_of(now[2]), c=pp_change(now[2], before[2], tr("la semana anterior", "the week before"))),
        lines, {"now": now[2], "before": before[2], "unit": "pct", "now_hm3": now[0], "before_hm3": before[0]},
        dates[i], open={"lens": "embalses", "semana": dates[i]}, tag="provisional")


def by_province(values: dict[str, float | None], index: dict[str, int]) -> dict[int, float]:
    """{world.json state index: value} of {INE province code: value}, without the missing ones."""
    return {index[p]: v for p, v in values.items() if v is not None and p in index}


def province_line(word: Text, entries: list[tuple[int, Text]], names: list[str]) -> dict:
    """'Más bajaron: Madrid (−5124, −27,6 %), …' with the provinces highlighted."""
    parts = [Text(es=f"{names[k]} ({t['es']})", en=f"{names[k]} ({t['en']})") for k, t in entries]
    return line(tr("{w}: {l}", "{w}: {l}").format(w=word, l=join_texts(parts)), states=[k for k, _ in entries])


def count_movers(now: dict[int, float], before: dict[int, float], names: list[str]) -> list[dict]:
    """Two lines, the provinces with the largest absolute falls and rises of a count, each with its % change."""
    d = {k: now[k] - before[k] for k in now if before.get(k)}
    shown = lambda k: Text(**{lang: f"{signed(d[k])[lang]}, {signed_pct(100 * d[k] / before[k])[lang]}"
                              for lang in ("es", "en")})
    lines = []
    for word, rev in ((tr("Más bajaron", "Largest falls"), False), (tr("Más subieron", "Largest rises"), True)):
        keys = [k for k in sorted(d, key=lambda k: (-d[k] if rev else d[k], names[k])) if (d[k] > 0) == rev and d[k]]
        if keys:
            lines.append(province_line(word, [(k, shown(k)) for k in keys[:TOP]], names))
    return lines


def viviendas_turisticas(src: dict, index: dict[str, int], names: list[str]) -> dict | None:
    """INE's tourist dwellings in the latest period against the same month a year earlier."""
    prev = src.get("previous")
    if not prev or not prev["nation"].get("dwellings") or not src.get("provinces"):
        return None
    (y, m), (py, pm) = (map(int, src["period"].split("-")), map(int, prev["period"].split("-")))
    now, before = src["nation"]["dwellings"], prev["nation"]["dwellings"]
    lines = [line(tr("{n} en {p}; en {q}, {b}", "{n} in {p}; in {q}, {b}").format(
        n=Num(now), p=month_year(y, m), q=month_year(py, pm), b=Num(before)))]
    lines += count_movers(by_province(src["provinces"], index), by_province(prev["provinces"], index), names)
    return item(
        "viviendas_turisticas", month_end(y, m), month_end(py, pm),
        tr("{a} frente a {b}", "{a} against {b}").format(a=capital(month_year(y, m)), b=month_year(py, pm)),
        tr("Viviendas turísticas: {n}, {c}", "Tourist dwellings: {n}, {c}").format(
            n=about_count(now, feminine=True),
            c=pct_change(now, before, tr("un año antes", "a year earlier"))),
        lines, {"now": now, "before": before, "unit": "count"}, src["period"], lens="tourist_homes", tag="experimental")


def price_movers(changes: dict[int, float], names: list[str], fmt=signed_pct) -> list[dict]:
    """The provinces whose price or share rose most (only those that rose at the decimal shown), and the one that rose
    least or fell most; with none that rose, the ones that fell most. Ties go by name."""
    if not changes:
        return []
    by_name = {names[k]: round(v, 1) for k, v in changes.items()}
    k_of = {names[k]: k for k in changes}
    shown = lambda ns: [(k_of[n], fmt(changes[k_of[n]])) for n in ns]
    rose = [n for n in ranked(by_name, lambda v: v, len(by_name)) if by_name[n] > 0][:TOP]
    if not rose:
        fell = [n for n in ranked(by_name, lambda v: v, len(by_name), reverse=False) if by_name[n] < 0][:TOP]
        return [province_line(tr("Más bajaron", "Largest falls"), shown(fell), names)] if fell else [
            line(tr("Ninguna provincia cambió a un decimal", "No province changed at one decimal"))]
    lines = [province_line(tr("Más subieron", "Rose most"), shown(rose), names)]
    low = ranked(by_name, lambda v: v, 1, reverse=False)[0]
    if low not in rose:
        v = by_name[low]
        word = tr("Menos subió", "Rose least") if v > 0 else tr("Más bajó", "Fell most") if v < 0 else tr("Igual", "Unchanged")
        lines.append(province_line(word, shown([low]), names))
    return lines


def valor_tasado(src: dict, index: dict[str, int], names: list[str]) -> dict | None:
    """The Ministry's appraised value of free-market housing in the latest quarter against the same quarter a year
    earlier, Spain and the provinces in %."""
    prev = src.get("previous")
    if not prev or prev.get("spain") is None:
        return None
    y, q = src["year"], src["quarter"]
    now, before = by_province(src["provinces"], index), by_province(prev["provinces"], index)
    changes = {k: 100 * (now[k] / before[k] - 1) for k in now if before.get(k)}
    euros = lambda x, d=1: tr("{x} €/m²", "€{x}/m²").format(x=Num(x, d))
    lines = [line(tr("{v} en el {p}; un año antes, {b}", "{v} in {p}; a year earlier, {b}").format(
        v=euros(src["spain"]), p=quarter_name(y, q), b=euros(prev["spain"])))] + price_movers(changes, names)
    return item(
        "valor_tasado", month_end(y, 3 * q), month_end(y - 1, 3 * q),
        tr("{a} frente al de {b}", "{a} against Q{q} {b}").format(a=capital(quarter_name(y, q)), b=y - 1, q=q),
        tr("Vivienda libre tasada: {v}, {c}", "Appraised free-market housing: {v}, {c}").format(
            v=euros(src["spain"], 0), c=pct_change(src["spain"], prev["spain"], tr("un año antes", "a year earlier"))),
        lines, {"now": src["spain"], "before": prev["spain"], "unit": "eur_m2"}, f"{y}T{q}",
        lens="home")


def padron(src: dict, index: dict[str, int], names: list[str], muni_names: dict[str, str],
           capitals: dict[str, int]) -> dict | None:
    """The Padrón of 1 January of the latest year against the year before: how many municipalities lost population,
    Spain, the provinces that lost, and the municipalities that gained and lost the most. The headline's place is the
    provinces that lost: the hexes of the municipalities that lost (some 2800) took far over a frame's 3 ms to outline
    with the CPU slowed ×4 (DECISIONS E200)."""
    y = src["year"]
    now_k, before_k = str(y), str(y - 1)
    nation = src["nation"]
    if nation.get(before_k) is None or nation.get(now_k) is None:
        return None
    munis = {g: (m["pop"][now_k], m["pop"][before_k]) for g, m in src["municipalities"].items()
             if m["pop"].get(now_k) is not None and m["pop"].get(before_k) is not None}
    new = sum(1 for m in src["municipalities"].values() if m["pop"].get(now_k) is not None) - len(munis)
    lost = {g for g, (a, b) in munis.items() if a < b}
    now, before = nation[now_k], nation[before_k]
    lines = [line(tr("{n} de los {t} municipios con cifra en los dos años", "{n} of the {t} municipalities with a figure in "
                     "both years").format(n=Num(len(lost)), t=Num(len(munis))))]
    lines += [line(tr("España: {n}, {c}", "Spain: {n}, {c}").format(n=Num(now), c=change(
        now - before, 0, tr("{d} más ({p})", "{d} more ({p})"), tr("{d} menos ({p})", "{d} fewer ({p})"),
        tr("igual que un año antes", "the same as a year earlier"), p=signed_pct(100 * (now / before - 1)))))]
    prov = {index[p]: v["pop"][now_k] - v["pop"][before_k] for p, v in src["provinces"].items()
            if p in index and v["pop"].get(now_k) is not None and v["pop"].get(before_k) is not None}
    losers = sorted((k for k, d in prov.items() if d < 0), key=lambda k: (prov[k], names[k]))
    if losers:
        lines.append(province_line(tr("Provincias que perdieron", "Provinces that lost"),
                                   [(k, signed(prov[k])) for k in losers], names))
    else:
        lines.append(line(tr("Ninguna provincia perdió población", "No province lost population")))
    gains = {g: a - b for g, (a, b) in munis.items()}
    for word, rev in ((tr("Municipio que más ganó", "Municipality that gained most"), True),
                      (tr("Municipio que más perdió", "Municipality that lost most"), False)):
        g = min(gains, key=lambda g: ((-gains[g]) if rev else gains[g], g), default=None)
        if g is not None and (gains[g] > 0) == rev and gains[g]:
            lines.append(line(tr("{w}: {n} ({d})", "{w}: {n} ({d})").format(w=word, n=muni_names[g], d=signed(gains[g])),
                              places=[muni_names[g]], cells=[capitals[g]] if g in capitals else None))
    if new:
        lines.append(line(tr("{n} municipios nuevos no tienen cifra de {y} y no cuentan",
                             "{n} new municipalities have no {y} figure and are left out").format(n=new, y=y - 1)
                          if new > 1 else tr("1 municipio nuevo no tiene cifra de {y} y no cuenta",
                                             "1 new municipality has no {y} figure and is left out").format(y=y - 1)))
    return item(
        "padron", f"{y}-01-01", f"{y - 1}-01-01",
        tr("1 de enero de {a} frente a 1 de enero de {b}", "1 January {a} against 1 January {b}").format(a=y, b=y - 1),
        capital(lost_share(len(lost) / len(munis) if munis else 0)),
        lines, {"now": now, "before": before, "unit": "count", "lost": len(lost), "compared": len(munis)}, str(y),
        lens="density", states=losers)


def lost_share(p: float) -> Text:
    """The Padrón headline: "casi la mitad de los municipios perdieron población en un año", "más o menos uno de cada
    tres municipios perdió población en un año", "más del 70 % de los municipios…" (game_copy.share_words)."""
    if not p:
        return tr("ningún municipio perdió población en un año", "no municipality lost population in a year")

    def one(lang):
        share = share_words(p, lang, feminine=False)
        half = not re.search(r"\b(uno de cada|one in)\b", share)  # "casi la mitad", "más del 70 %": "de los municipios"
        if lang == "es":
            return f"{share} de los municipios perdieron población en un año" if half else \
                f"{share} municipios perdió población en un año"
        return f"{share} of the municipalities lost population in a year" if half else \
            f"{share} municipalities lost population in a year"
    return Text(es=one("es"), en=one("en"))


def incendios(src: dict, grid: HexGrid, proj, owner: list[int]) -> dict | None:
    """EFFIS's burnt area in the last complete season the file keeps against the year before and the mean of the other
    years, and the largest perimeters of that season, one fire each. EFFIS has no release calendar: the item is the
    last whole year, not a new release. The headline has no hexes of its own: the wildfires lens colours the burnt
    land, and outlining the year's some 800 scattered hexes cost a frame several times what a few provinces do. With no
    area in the other years there is no mean, and the headline leaves it out."""
    first, last = src["years"]
    if last - 1 < first:
        return None
    area, count = Counter(), Counter()
    for f in src["fires"]:
        area[f["year"]] += f["area_ha"]
        count[f["year"]] += 1
    others = [area[y] for y in range(first, last)]
    mean = sum(others) / len(others)
    fires = [f for f in src["fires"] if f["year"] == last]
    land = lambda cells: [c for c in cells if 0 <= c < grid.size and owner[c] >= 0]
    perimeters = tr("perímetro", "perimeter") if count[last] == 1 else tr("perímetros", "perimeters")
    exact = tr("{a} ha en {n} {w} del EFFIS", "{a} ha in {n} EFFIS {w}").format(
        a=Num(round(area[last])), n=Num(count[last]), w=perimeters)
    if mean:
        exact = exact + tr("; media de {f}-{b}, {m} ha", "; {f}-{b} mean, {m} ha").format(f=first, b=last - 1,
                                                                                     m=Num(round(mean)))
    lines = [line(exact), line(tr("{y}: {a} ha", "{y}: {a} ha").format(y=last - 1, a=Num(round(area[last - 1]))))]
    for f in sorted(fires, key=lambda f: (-f["area_ha"], f["month"], f["province"] or ""))[:TOP]:
        m = tr(MONTHS[f["month"] - 1], EN_MONTHS[f["month"] - 1])
        text = (tr("Incendio de {m} en {p}: {a} ha", "Fire of {m} in {p}: {a} ha") if f["province"]
                else tr("Incendio de {m}, sin provincia: {a} ha", "Fire of {m}, no province: {a} ha"))
        lines.append(line(text.format(m=m, p=f["province"] or "", a=Num(round(f["area_ha"]))),
                          places=[f["province"]] if f["province"] else None, cells=land(burnt_cells([f], proj, grid))))
    head = tr("Incendios de {y}: {a} quemadas", "Wildfires of {y}: {a} burnt")
    if mean:
        head = tr("Incendios de {y}: {a} quemadas, {r} veces la media de {f}-{b}",
                  "Wildfires of {y}: {a} burnt, {r} times the {f}-{b} mean")
    return item(
        "incendios", f"{last}-12-31", f"{last - 1}-12-31",
        (tr("{a} frente a {b} y a la media de {f}-{b}", "{a} against {b} and the {f}-{b} mean") if mean
         else tr("{a} frente a {b}", "{a} against {b}")).format(a=last, b=last - 1, f=first),
        head.format(y=last, a=about_count(area[last], tr("ha", "ha"), feminine=True),
                    r=tr(rounded(area[last] / mean, "es"), rounded(area[last] / mean, "en")) if mean else "",
                    f=first, b=last - 1),
        lines, {"now": area[last], "before": area[last - 1], "mean": mean, "unit": "ha"}, str(last), lens="wildfires")


def banda_ancha(src: dict, index: dict[str, int], names: list[str]) -> dict | None:
    """Households a network reaches at 100 Mbps in June of the latest year against June of the year before, Spain and
    the provinces in points."""
    prev = src.get("previous")
    if not prev or prev.get("nation") is None or src.get("nation") is None:
        return None
    y = src["year"]
    now, before = 100 * src["nation"], 100 * prev["nation"]
    p_now, p_before = by_province(src.get("provinces") or {}, index), by_province(prev.get("provinces") or {}, index)
    changes = {k: 100 * (p_now[k] - p_before[k]) for k in p_now if k in p_before}
    june = lambda yy: tr(f"junio de {yy}", f"June {yy}")
    return item(
        "banda_ancha", f"{y}-06-30", f"{y - 1}-06-30",
        tr("Junio de {a} frente a junio de {b}", "June {a} against June {b}").format(a=y, b=y - 1),
        tr("Cobertura a 100 Mbps: {p} de los hogares, {c}", "Coverage at 100 Mbps: {p} of households, {c}").format(
            p=pct_of(now), c=pp_change(now, before, tr("un año antes", "a year earlier"))),
        price_movers(changes, names, points), {"now": now, "before": before, "unit": "pp"}, str(y), lens="broadband")


def movers(entries: list[tuple[str, float, float, int | None]], unit: Text | None = None) -> list[dict]:
    """The three largest absolute gains and falls of (name, now, before, cell), one line each with their hexes."""
    lines = []
    d = {name: (now - before, cell) for name, now, before, cell in entries}
    for word, rev in ((tr("Más ganaron", "Largest gains"), True), (tr("Más perdieron", "Largest falls"), False)):
        keys = [k for k in ranked(d, lambda v: round(v[0]), len(d), rev) if (round(d[k][0]) > 0) == rev and round(d[k][0])][:TOP]
        if not keys:
            continue
        parts = [Text(**{lang: f"{k} ({signed(d[k][0])[lang]}{(' ' + unit[lang]) if unit else ''})" for lang in ("es", "en")})
                 for k in keys]
        lines.append(line(tr("{w}: {l}", "{w}: {l}").format(w=word, l=join_texts(parts)), places=keys,
                          cells=[d[k][1] for k in keys if d[k][1] is not None]))
    return lines


def aeropuertos(infra: dict) -> dict | None:
    """AENA's passengers in the latest year against the year before (from its own % change, spain_infrastructure); the
    change counts the airports with both years, the total every airport."""
    airports = infra.get("airports") or []
    pairs = [a for a in airports if a.get("enplanements") is not None and a.get("enplanements_prev") is not None]
    if not pairs:
        return None
    y = airports[0]["year"]
    now = sum(a["enplanements"] or 0 for a in airports)
    both, before = sum(a["enplanements"] for a in pairs), sum(a["enplanements_prev"] for a in pairs)
    lines = [line(tr("{n} pasajeros en {y}; en {b}, {p}", "{n} passengers in {y}; in {b}, {p}").format(
        n=Num(now), y=y, b=y - 1, p=Num(before)))]
    lines += movers([(a["name"], a["enplanements"], a["enplanements_prev"], a.get("cell")) for a in pairs])
    if (n := len(airports) - len(pairs)):
        lines.append(line(tr("{n} sin cifra de {y} no cuentan en la variación",
                             "{n} without a {y} figure are left out of the change").format(n=n, y=y - 1)))
    return item(
        "aeropuertos", f"{y}-12-31", f"{y - 1}-12-31",
        tr("{a} frente a {b}", "{a} against {b}").format(a=y, b=y - 1),
        tr("Aeropuertos de Aena: {n}, {c}", "Aena airports: {n}, {c}").format(
            n=about_count(now, tr("pasajeros", "passengers")),
            c=pct_change(both, before, tr("en {y}", "{y}").format(y=y - 1))),
        lines, {"now": now, "before": before, "unit": "count"}, str(y),
        cells=[a["cell"] for a in airports if a.get("cell") is not None])


def puertos(src: dict, infra: dict) -> dict | None:
    """Puertos del Estado's freight in the latest year against the year before, the TOTAL row and each Port
    Authority's cumulative of December."""
    y = src["year"]
    total = src.get("total") or {}
    if str(y - 1) not in total:
        return None
    cell = {p["id"]: p.get("cell") for p in infra.get("ports") or []}
    now, before = total[str(y)], total[str(y - 1)]
    entries = [(p["name"], p["tonnes"], p["tonnes_prev"], cell.get(p["id"])) for p in src["ports"]
               if p.get("tonnes_prev") is not None]
    return item(
        "puertos", f"{y}-12-31", f"{y - 1}-12-31",
        tr("{a} frente a {b}", "{a} against {b}").format(a=y, b=y - 1),
        tr("Puertos del Estado: {n}, {c}", "Puertos del Estado: {n}, {c}").format(
            n=about_count(now, tr("toneladas", "tonnes"), feminine=True),
            c=pct_change(now, before, tr("en {y}", "{y}").format(y=y - 1))),
        [line(tr("{n} t en {y}; en {b}, {p} t", "{n} t in {y}; in {b}, {p} t").format(n=Num(now), y=y, b=y - 1,
                                                                                    p=Num(before)))]
        + movers(entries, tr("t", "t")), {"now": now, "before": before, "unit": "t"}, str(y),
        cells=[c for c in cell.values() if c is not None])


def trillions(x: float) -> Text:
    return tr("{x} billones de €", "€{x} trillion").format(x=Num(x / 1e12, 2))


STAGES = {"Avance": tr("avance", "advance estimate"), "Provisional": tr("provisional", "provisional"),
          "Definitivo": tr("definitivo", "final")}  # INE's estimate stages (T3_TipoDato), as each language says them


def pib(src: dict, index: dict[str, int], names: list[str]) -> dict | None:
    """INE's GDP at current prices, Spain and the provinces, in the latest year with every province against the year
    before, each year with INE's estimate stage; and Spain's next year when the table already has it and INE says
    which stage it is (without the stage, no line). A latest year that is not final is tagged provisional."""
    y = src["year"]
    series, status = src.get("nation_series") or {}, src.get("status") or {}
    now, before = series.get(str(y)), series.get(str(y - 1))
    if now is None or before is None:
        return None
    stage = lambda yy: STAGES.get(status.get(str(yy)))
    year = lambda yy: tr("{y} ({s})", "{y} ({s})").format(y=yy, s=stage(yy)) if stage(yy) else tr(str(yy), str(yy))
    changes = {index[p]: 100 * (s[str(y)] / s[str(y - 1)] - 1) for p, s in src["series"].items()
               if p in index and s.get(str(y)) and s.get(str(y - 1))}
    lines = price_movers(changes, names)
    if (ahead := series.get(str(y + 1))) is not None and stage(y + 1):
        lines.append(line(tr("La tabla 80109 ya da España en {y}: {v} ({c})", "Table 80109 already gives Spain in {y}: {v} ({c})").format(
            y=year(y + 1), v=trillions(ahead), c=signed_pct(100 * (ahead / now - 1)))))
    return item(
        "pib", f"{y}-12-31", f"{y - 1}-12-31",
        tr("{a} frente a {b}", "{a} against {b}").format(a=year(y), b=year(y - 1)),
        tr("PIB de España en {y}: {v}, {c}, sin descontar la inflación",
           "Spain's GDP in {y}: {v}, {c}, inflation not taken out").format(
            y=year(y), v=trillions(now), c=pct_change(now, before, tr("en {b}", "{b}").format(b=y - 1))),
        lines, {"now": now, "before": before, "unit": "eur", "stage": status.get(str(y)),
                "previous_stage": status.get(str(y - 1))}, str(y),
        tag="provisional" if status.get(str(y)) not in (None, "Definitivo") else None)


def listas_espera(src: dict, index: dict[str, int]) -> dict | None:
    """SISLE's mean days on the surgical waiting list on the latest cut against the same cut a year earlier, the
    comparison the ministry's own summary makes; the specialist list's figure, and the communities whose mean rose and
    fell the most in days, outlined by their provinces. Only communities with at least MIN_LIST surgical patients on
    the latest cut can move it: Ceuta's and Melilla's lists of about 900 swing by weeks on a few dozen patients."""
    cut = src["latest"]
    before_cut = f"{int(cut[:4]) - 1}{cut[4:]}"
    lists = src["lists"]
    surgery, consult = lists["surgery"], lists["consult"]
    if before_cut not in surgery["nation"]:
        return None
    now, before = surgery["nation"][cut]["days"], surgery["nation"][before_cut]["days"]
    on = lambda iso: tr("a {d}", "on {d}").format(d=day(iso))
    fewer = lambda d, b: change(d, 0, tr("{d} más que {vs} ({b})", "{d} more than {vs} ({b})"),
                                tr("{d} menos que {vs} ({b})", "{d} fewer than {vs} ({b})"),
                                tr("igual que {vs}", "the same as {vs}"), vs=on(before_cut), b=b)
    lines = [line(tr("{a}, {n} días; {b}, {p}", "{a}, {n} days; {b}, {p}").format(
        a=capital(on(cut)), n=now, b=on(before_cut), p=before))]
    if (c := consult["nation"].get(cut)) and (cb := consult["nation"].get(before_cut)):
        lines.append(line(tr("Espera para el especialista: {n} días, {c}", "Specialist wait: {n} days, {c}").format(
            n=c["days"], c=fewer(c["days"] - cb["days"], cb["days"]))))
    deltas = {code: (comm["series"][cut]["days"] - comm["series"][before_cut]["days"], comm["series"][cut]["days"])
              for code, comm in surgery["communities"].items()
              if (comm["latest"].get("patients") or 0) >= MIN_LIST
              and (comm["series"].get(cut) or {}).get("days") is not None
              and (comm["series"].get(before_cut) or {}).get("days") is not None}
    name = lambda code: COMMUNITY_NAMES[code]
    shown = lambda k: tr("{n} ({d} días, hasta {v})", "{n} ({d} days, to {v})").format(
        n=name(k), d=signed(deltas[k][0]), v=deltas[k][1])
    for word, rev in ((tr("Más subieron", "Largest rises"), True), (tr("Más bajaron", "Largest falls"), False)):
        moved = [k for k in sorted(deltas, key=lambda k: (-deltas[k][0] if rev else deltas[k][0], k))
                 if (deltas[k][0] > 0) == rev and deltas[k][0]][:TOP]
        if moved:
            lines.append(line(tr("{w}: {l}", "{w}: {l}").format(w=word, l=join_texts([shown(k) for k in moved])),
                              states=[index[p] for k in moved for p in COMMUNITIES[k][1] if p in index]))
    return item(
        "listas_espera", cut, before_cut,
        tr("{a} frente a {b}", "{a} against {b}").format(a=capital(day(cut)), b=day(before_cut)),
        tr("Espera quirúrgica media: {n} días, {c}", "Mean surgical wait: {n} days, {c}").format(
            n=now, c=change(now - before, 0, tr("{d} más que un año antes", "{d} more than a year earlier"),
                            tr("{d} menos que un año antes", "{d} fewer than a year earlier"),
                            tr("igual que un año antes", "the same as a year earlier"))),
        lines, {"now": now, "before": before, "unit": "days"}, cut[:7], lens="surgery_wait")


def aguas_bano(doc: dict | None) -> dict | None:
    """The bathing-water points classed «insuficiente» in the latest season against the season before, both from the
    evolution table of the same report (Tabla 40, so one download, F76); the other classes in the lines. The headline
    flies to the poor points' hexes; the lens comes with its own panel, so, as the reservoirs, it opens from the card's
    button (`open`) and never from a click that must keep the feed on screen."""
    if not doc:
        return None
    evo, season = doc["totals"]["evolution"], doc["season"]
    if season - 1 not in evo["years"]:
        return None
    now_k, before_k = evo["years"].index(season), evo["years"].index(season - 1)
    count = lambda c, k: evo[c][k]  # noqa: E731
    poor, poor_before = count("insuficiente", now_k), count("insuficiente", before_k)
    lines = [line(tr("{name}: {n} puntos; en {y}, {b}", "{name}: {n} points; in {y}, {b}").format(
        name=AGUAS_NAMES[c], n=Num(count(c, now_k)), y=season - 1, b=Num(count(c, before_k))))
        for c in AGUAS_NAMES]
    pts = doc["points"]
    cells = sorted({pts["cell"][k] for k, v in enumerate(pts["class"]) if v == 3})
    title = tr("Agua de baño insuficiente en {n} puntos, {c}", "Poor bathing water at {n} points, {c}").format(
        n=poor, c=change(poor - poor_before, 0, tr("{d} más que en {y}", "{d} more than in {y}"),
                         tr("{d} menos que en {y}", "{d} fewer than in {y}"), tr("igual que en {y}", "the same as in {y}"),
                         y=season - 1))
    return item("aguas_bano", f"{season}-12-31", f"{season - 1}-12-31",
                tr("Temporada {a} frente a {b}", "{a} season against {b}").format(a=season, b=season - 1),
                title, lines, {"now": poor, "before": poor_before, "unit": "points"}, str(season),
                cells=cells, open={"lens": "aguas_bano"})


def nombres(src: dict | None, index: dict[str, int]) -> dict | None:
    """The names most given to the babies born in Spain in the latest year INE publishes against the year before: the
    first of each sex, and the name that rose the most in Spain's list among the ten first (one from outside the
    hundred counts as rising from 101), or, when none rose, that the ten keep last year's order. A first name's line
    lights the provinces of the communities it leads that year, alone or tied (`index`: province code → world.json
    state). The card's title and button open the baby names lens on its default view, that year's boys."""
    if not src or len(src.get("years", [])) < 2:
        return None
    y, p = src["years"][-1], src["years"][-2]
    now, before = src["spain"][str(y)], src["spain"][str(p)]
    first = {s: now[s]["top"][0] for s in ("m", "f")}
    title = tr("Los nombres más puestos en {y}: {m} a los niños y {f} a las niñas",
               "The names most given in {y}: {m} to boys and {f} to girls").format(y=y, m=first["m"][0], f=first["f"][0])
    lines = []
    for sex, word, noun in (("m", tr("Niños", "Boys"), tr("niños", "boys")),
                            ("f", tr("Niñas", "Girls"), tr("niñas", "girls"))):
        name, n = first[sex]
        prev = before[sex]["top"][0][0]
        same = tr("también el más puesto en {p}", "also the most given in {p}") if prev == name else \
            tr("en {p} el más puesto fue {prev}", "in {p} the most given was {prev}")
        def leads(top, name=name):
            lead = nombres_leader(top)
            return lead == name or (isinstance(lead, tuple) and name in lead[1])
        led = [prov for code, c in src["communities"][str(y)].items() if leads(c[sex]["top"])
               for prov in COMMUNITIES[code][1] if prov in index]
        lines.append(line(tr("{w}: {name}, puesto a {n} {noun}; {same}", "{w}: {name}, given to {n} {noun}; {same}").format(
            w=word, name=name, n=Num(n), noun=noun, same=same.format(p=p, prev=prev)), states=[index[q] for q in led]))
        rank_before = {r[0]: k + 1 for k, r in enumerate(before[sex]["top"])}
        rises = {r[0]: rank_before.get(r[0], len(before[sex]["top"]) + 1) - (k + 1)
                 for k, r in enumerate(now[sex]["top"][:10])}
        best = ranked(rises, lambda v: v, 1)[0]
        if rises[best] > 0:
            k = next(i for i, r in enumerate(now[sex]["top"]) if r[0] == best) + 1
            frm = rank_before.get(best)
            lines.append(line((tr("{w}, el que más sube entre los diez primeros: {name}, del puesto {a} al {b}",
                                  "{w}, the one that rose most among the first ten: {name}, from place {a} to {b}")
                               if frm else
                               tr("{w}, el que más sube entre los diez primeros: {name}, que en {p} no estaba entre los "
                                  "cien", "{w}, the one that rose most among the first ten: {name}, outside the hundred "
                                  "in {p}")).format(w=word, name=best, a=frm or 0, b=k, p=p)))
        else:
            lines.append(line(tr("{w}: los diez primeros, en el mismo orden que en {p}",
                                 "{w}: the first ten, in the same order as in {p}").format(w=word, p=p)))
    status = src.get("status", {}).get(str(y)) == "provisional"
    period = tr("{a} frente a {b}", "{a} against {b}").format(a=y, b=p)
    if status:
        period = period + tr(" (datos provisionales)", " (provisional figures)")
    return item("nombres", f"{y}-12-31", f"{p}-12-31", period, title, lines,
                {"boys": first["m"][1], "girls": first["f"][1], "unit": "babies"}, str(y),
                lens="nombre_bebes", open={"lens": "nombre_bebes", "nombres": f"{y}-{NOMBRES_SEX}"})


# --- the feed ---------------------------------------------------------------------------------------------------

def escasez(doc: dict | None) -> dict | None:
    """The scarcity units in Emergencia and Alerta in the latest month against the month before, MITECO's own
    comparison («respecto al mes anterior»), counting the units as the reports' tables print them
    (spain_escasez.counts); the lines under it give the units in Alerta and name those in Emergencia, lighting their
    hexes. One figure a sentence (A128): the month before's Alerta count stays in `values`."""
    if not doc or len(doc.get("months", [])) < 2:
        return None
    months, units = doc["months"], doc["units"]
    now, before = months[-1], months[-2]
    (e, a), (e0, a0) = counts(doc, now), counts(doc, before)
    (y, m), (py, pm) = map(int, now.split("-")), map(int, before.split("-"))
    prev = tr(f"en {MONTHS[pm - 1]}", f"in {EN_MONTHS[pm - 1]}")
    word = lambda n: tr("unidad", "unit") if n == 1 else tr("unidades", "units")
    title = tr("Escasez de agua en las cuencas intercomunitarias: {e} {u} en emergencia, {c}",
               "Water scarcity in the intercommunity basins: {e} {u} in emergency, {c}").format(
        e=Num(e), u=word(e), c=change(e - e0, 0, tr("{d} más que {vs}", "{d} more than {vs}"),
                                      tr("{d} menos que {vs}", "{d} fewer than {vs}"),
                                      tr("las mismas que {vs}", "the same as {vs}") if e != 1 else
                                      tr("la misma que {vs}", "the same as {vs}"), vs=prev))
    lines = [line(tr("{a} {u} en alerta en {p}", "{a} {u} on alert in {p}").format(
        a=Num(a), u=word(a), p=month_year(y, m)))]
    k = len(months) - 1
    worst = {i: [name for name, sc in printed(u, k, doc["plans"][k]) if sc == "3"] for i, u in enumerate(units)}
    if names := sorted((n for ns in worst.values() for n in ns), key=lambda n: (name_key(n), n)):
        cells = [c for start, length, i in doc["cell_unit"] if worst[i] for c in range(start, start + length)]
        lines.append(line(tr("En emergencia: {l}", "In emergency: {l}").format(l=", ".join(names)), places=names,
                          cells=cells))
    return item("escasez", month_end(y, m), month_end(py, pm),
                tr("{a} frente a {b}", "{a} against {b}").format(a=capital(month_year(y, m)), b=month_year(py, pm)),
                title, lines, {"now": e, "before": e0, "alert": a, "alert_before": a0, "unit": "count"}, now,
                open={"lens": "escasez", "escasez_mes": now})


def feed(items: list[dict | None]) -> list[dict]:
    """The items there are, newest data first, then by id."""
    return sorted((i for i in items if i), key=lambda i: (-date.fromisoformat(i["date"]).toordinal(), i["id"]))


def build() -> None:
    world = load_interim("_world")
    grid, proj, owner = HexGrid(**world["grid"]), active().world_projection(world), world["owner"]
    web_world = load_web("world.json")
    names = [s["name"] for s in web_world["states"]]
    index = {s["fips"]: k for k, s in enumerate(web_world["states"])}
    muni_names = {c["geoid"]: c["name"] for c in web_world["counties"]}
    capitals = municipality_cells(grid, owner, proj, load_interim("siane")["municipalities"])
    infra = load_web("infrastructure.json")
    items = {
        "embalses": embalses(load_web("embalses.json", optional=True)),
        "viviendas_turisticas": viviendas_turisticas(load_interim("ine_viviendas_turisticas"), index, names),
        "valor_tasado": valor_tasado(load_interim("mivau_valor_tasado"), index, names),
        "padron": padron(load_interim("ine_padron"), index, names, muni_names, capitals),
        "incendios": incendios(load_interim("effis_incendios"), grid, proj, owner),
        "banda_ancha": banda_ancha(load_interim("cobertura_banda_ancha"), index, names),
        "aeropuertos": aeropuertos(infra),
        "puertos": puertos(load_interim("puertos_estado"), infra),
        "pib": pib(load_interim("ine_pib"), index, names),
        "listas_espera": listas_espera(load_interim("sisle_listas_espera"), index),
        "aguas_bano": aguas_bano(load_web("aguas.json", optional=True)),
        "escasez": escasez(load_web("escasez.json", optional=True)),
        "nombres": nombres(load_interim("ine_nombres_nacidos"), index),
    }
    skipped = [k for k, v in items.items() if v is None]
    out = feed(list(items.values()))
    write_web(f"{FILE}.json", {"items": out})
    print(f"    {len(out)} items" + (f"; no previous period for {', '.join(skipped)}" if skipped else ""))


# --- check ------------------------------------------------------------------------------------------------------

ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def _is_iso(s) -> bool:
    try:
        return bool(ISO.fullmatch(s)) and date.fromisoformat(s).isoformat() == s
    except (TypeError, ValueError):
        return False


def check(web_dir) -> list[tuple[str, str]]:
    """novedades.json against the files it speaks of: its sources, lenses, hexes and provinces exist; ids are unique
    and the items newest first; the reservoirs headline is the Σ of embalses.json's last two weeks, the Padrón's Spain
    nation.json's population, the airports' total Σ infrastructure.json's passengers, the waiting list's Spain and cut
    those of its lens in lenses.json. NOTE without the file."""
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json: not built (Spain only)")]
    read = lambda name: read_web(web_dir, name, optional=True)
    items = read(f"{FILE}.json").get("items", [])
    sources = {s["id"] for s in read("sources.json") or []}
    world = read("world.json") or {}
    owner = world.get("owner") or []
    n_states = len(world.get("states") or [])
    lenses = {l["id"] for l in (read("lenses.json") or {}).get("lenses", [])}
    bad: list[str] = []
    ids = [i.get("id") for i in items]
    if dup := sorted(k for k, n in Counter(ids).items() if n > 1):
        bad.append(f"duplicate ids {dup}")
    dates = [i.get("date") for i in items]
    if not all(_is_iso(d) for d in dates):
        bad.append(f"dates not ISO: {[d for d in dates if not _is_iso(d)]}")
    elif dates != sorted(dates, reverse=True):
        bad.append("items not sorted by date, newest first")
    for it in items:
        what = it.get("id")
        if it.get("source") not in sources:
            bad.append(f"{what}: source {it.get('source')!r} not in sources.json")
        if it.get("previous_date") is not None and not _is_iso(it["previous_date"]):
            bad.append(f"{what}: previous_date not ISO")
        for place in [it, *it.get("lines", [])]:
            off = [c for c in place.get("cells", []) if not (isinstance(c, int) and 0 <= c < len(owner) and owner[c] >= 0)]
            if off:
                bad.append(f"{what}: {len(off)} cells off the land of world.json ({off[:3]})")
            if any(not (isinstance(s, int) and 0 <= s < n_states) for s in place.get("states", [])):
                bad.append(f"{what}: a states index outside world.json states")
        ext = EXTENSION_LENSES.get(it.get("lens"))
        if it.get("lens") and it["lens"] not in lenses and not (ext and (web_dir / ext).exists()):
            bad.append(f"{what}: lens {it['lens']!r} not in lenses.json")
        data = EXTENSION_LENSES.get(o.get("lens"), f"{o.get('lens')}.json") if (o := it.get("open")) else None
        if o and not (web_dir / data).exists():
            bad.append(f"{what}: opens {o.get('lens')!r} with no {data}")
    by_kind = {it.get("kind"): it for it in items}
    bad += cross_checks(by_kind, read)
    if bad:
        return [("FAIL", f"{FILE}.json: " + "; ".join(bad))]
    per = Counter(it.get("kind") for it in items)
    out = [("PASS", f"{FILE}.json: {len(items)} items ({', '.join(f'{k} {per[k]}' for k in KINDS if per[k])}), "
                    f"newest {dates[0] if dates else '-'}, cross-checked with embalses, escasez, nation, "
                    "infrastructure and lenses")]
    if missing := [k for k in KINDS if not per[k]]:
        out.append(("NOTE", f"{FILE}.json: no item for {', '.join(missing)} (no previous period in its source)"))
    return out


def cross_checks(by_kind: dict, read) -> list[str]:
    bad = []
    if (it := by_kind.get("embalses")) and (doc := read("embalses.json")):
        i = doc["dates"].index(it["date"]) if it["date"] in doc["dates"] else None
        if i is None or doc["dates"][-1] != it["date"] or i < 1 or doc["dates"][i - 1] != it["previous_date"]:
            bad.append("embalses: its weeks are not the last two of embalses.json")
        else:
            for k, key in ((i, "now_hm3"), (i - 1, "before_hm3")):
                if sum(b["actual"][k] or 0 for b in doc["basins"]) != it["values"][key]:
                    bad.append(f"embalses: {key} is not Σ basins of {doc['dates'][k]}")
    if (it := by_kind.get("padron")) and (nat := read("nation.json")):
        if nat["nation"].get("population") != it["values"]["now"]:
            bad.append(f"padron: Spain {it['values']['now']}, nation.json {nat['nation'].get('population')}")
    if (it := by_kind.get("aeropuertos")) and (infra := read("infrastructure.json")):
        total = sum(a.get("enplanements") or 0 for a in infra.get("airports", []))
        if total != it["values"]["now"]:
            bad.append(f"aeropuertos: {it['values']['now']} passengers, infrastructure.json {total}")
    if (it := by_kind.get("escasez")) and (doc := read("escasez.json")):
        got = counts(doc, doc["months"][-1])
        if (it["date"][:7], it["values"]["now"], it["values"]["alert"]) != (doc["months"][-1], *got):
            bad.append(f"escasez: {it['values']['now']} and {it['values']['alert']} on {it['date']}, escasez.json {got} "
                       f"in {doc['months'][-1]}")
        memoria = memoria_totals()  # the comparison of the title, against what the memorias say of both months
        for month, key in ((doc["months"][-1], "now"), (doc["months"][-2], "before")):
            if month in memoria and memoria[month][0] != it["values"][key]:
                bad.append(f"escasez: {it['values'][key]} units in Emergencia in {month}, the memoria "
                           f"{memoria[month][0]}")
    if (it := by_kind.get("listas_espera")) and (doc := read("lenses.json")):
        lens = next((l for l in doc.get("lenses", []) if l.get("id") == it.get("lens")), {})
        national, cut = lens.get("national"), (lens.get("sisle") or {}).get("cut")
        if national != it["values"]["now"] or cut != it["date"]:
            bad.append(f"listas_espera: {it['values']['now']} days on {it['date']}, lens {it.get('lens')} {national} "
                       f"on {cut}")
    return bad

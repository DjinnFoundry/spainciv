"""Businesses won and lost: the lens «Saldo de empresas» (`empresas_saldo`, group Prosperity, after the labour lenses)
and the figures of the Economy advisor's «Empresas activas» section (empresas.json). DECISIONS E698-E700, A388.

* **Figures**: INE's active enterprises on 1 January (DIRCE, table 4721; sources/es/ine_dirce.py), counted where each
  has its head office, from 1 January 2023 (the first year INE calls comparable, F296) to the last year of the file.
  It is a net change: the enterprises there now minus those there then, not how many opened and closed.
* **Units** (E698): the codes of both years are joined first (`units_of`): a municipality segregated on or after 1
  January of the first year counts with its parent in both (Galdakao and Usansolo); one segregated before has its own
  row, even a secret one, and stays apart (Ronda keeps its figure without Montecorto and Serrato). Codes without
  figures are ignored, and a code with figures that is neither on the map nor in municipios_cambios.csv fails. A unit
  with a numeric total in both years and MIN_FIRMS or more in the first carries its own change; the rest of each
  province, in both years, is the province's total less its own units, so it is exact and holds the secret
  municipalities too. Ceuta and Melilla have no rest.
* **Hexes**: each map municipality takes its unit's rate (last ÷ first − 1), and a hex shows the mean of its
  municipalities' rates weighted by their residents on it (the `weights` spain.py passes, E211's rule).
* **Tooltip lines** (E699): one per unit, in a file of its own (PLACES), with the four groups INE publishes by
  municipality; a hex lists up to three units, the most residents first (spain_migration.cell_units).

spain.py calls `build()`, puts the lens after the labour lenses and writes FILES; `check()` validates what it wrote.
"""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from pathlib import Path

from ..core.lang import Text, and_list, join_texts, tr
from ..core.store import interim_dir, load_interim, read_web, web_dir as store_web_dir
from ..countries import active
from ..sources.es.ine_dirce import PARTS, SECRET, SERVICE_GROUPS
from ..sources.es.provinces import PROVINCES, display_name
from . import lens_files
from .game_copy import headline_problems, rounded, web_problems
from .lenses import places_file
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .spain_novedades import pct_of, signed, signed_pct
from .spain_trabajo import changes_for, load_changes

SOURCES = ["ine_dirce_municipios"]
SOURCE = SOURCES[0]
LENS = "empresas_saldo"
FILE = "empresas"  # web/data/empresas.json, the advisor's figures
PLACES = "empresas_lugares"  # the tooltip lines (places_from)
FILES = [FILE, PLACES]
VERSION = 1
# A unit carries its own change from this many enterprises on 1 January of the first year (our convention, E698, which
# gives `median_change` by size): below it the change is mostly chance.
MIN_FIRMS = 100
SMALL = (4, 20)  # the size band the description quotes `median_change` for: 4 to 19 enterprises in the first year
DIGITS = 3  # a rate (a fraction) keeps the lens's 0.1 %, so a hex of one unit reads as its line (one rounding, not two)
# ColorBrewer BrBG, 7 steps, as the migration lenses (E211): brown lost, teal gained, white is no change.
RAMP = ["#8c510a", "#d8b365", "#f6e8c3", "#f5f5f5", "#c7eae5", "#5ab4ac", "#01665e"]
# Gzipped sizes check() allows, about 20 % above what the build of 4 December 2026 wrote (E698).
BUDGET = {PLACES: 95_000, FILE: 4_000}
GROUP_NAMES = {  # the four groups INE publishes by municipality; services here are J to S (no public administration)
    "industria": tr("industria", "industry"),
    "construccion": tr("construcción", "construction"),
    "comercio": tr("comercio, transporte y hostelería", "trade, transport and hospitality"),
    "servicios": tr("resto de servicios", "other services"),
}
SERVICE_NAMES = {
    "informacion": tr("Información y comunicaciones", "Information and communication"),
    "financieras": tr("Actividades financieras y de seguros", "Financial and insurance activities"),
    "inmobiliarias": tr("Actividades inmobiliarias", "Real estate activities"),
    "profesionales": tr("Actividades profesionales, técnicas y administrativas",
                        "Professional, technical and administrative activities"),
    "educacion_sanidad": tr("Educación, sanidad y servicios sociales", "Education, health and social services"),
    "otros": tr("Otros servicios personales", "Other personal services"),
}
# The headline's subjects with their verb «haber».
HAS, HAVE = tr("ha", "has"), tr("han", "have")
SUBJECTS = {
    "industria": (tr("La industria", "Industry"), HAS),
    "construccion": (tr("La construcción", "Construction"), HAS),
    "comercio": (tr("El comercio, el transporte y la hostelería", "Trade, transport and hospitality"), HAVE),
    "servicios": (tr("El resto de servicios", "Other services"), tr("ha", "have")),  # singular in Spanish only
}
LINKS = {"table": "https://www.ine.es/jaxiT3/Tabla.htm?t=4721",
         "method": "https://www.ine.es/daco/daco42/dirce/metodologia_municipios_dirce.pdf",
         "ioe": "https://www.ine.es/dynt3/metadatos/es/RespuestaDatos.html?oper=43",
         "licence": "https://www.ine.es/aviso_legal"}


# ------------------------------------------------------------------ units


def _num(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _add(cells: list) -> int | str | None:
    """Several codes' cells of one year added: secret if any is, None if none has a figure."""
    if any(c == SECRET for c in cells):
        return SECRET
    nums = [c for c in cells if _num(c)]
    return sum(nums) if nums else None


def _joins(change, child: str, munis: dict[str, dict], first: int) -> bool:
    """Whether a segregation's new code counts with its parent: when it split off on or after 1 January of the first
    year; undated, when the new code has no row that year (a secret cell is a row: the INE already counts it apart)."""
    if change.fecha:
        return change.fecha >= f"{first}-01-01"
    return (munis.get(child) or {"total": [None]})["total"][0] is None


def joined_codes(munis: dict[str, dict], map_codes: set[str], first: int) -> list[list[str]]:
    """The DIRCE codes with figures, joined into groups over the years (module docstring, Units): an old code with the
    map municipality it became, and a segregation's new code with its parent when it split off from the first year on
    (`_joins`). A code with figures neither on the map nor in the changes file fails."""
    changes = changes_for(load_changes(), "dirce")
    has = {c for c, m in munis.items() if any(v is not None for v in m["total"])}
    known = map_codes | {c.codigo for c in changes}
    if unknown := sorted(has - known):
        raise ValueError(f"empresas: codes with figures neither on the map nor in municipios_cambios.csv: {unknown[:10]}")
    parent = {c: c for c in has}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            x = parent[x]
        return x

    for ch in changes:
        if ch.tipo == "sin_destino" or ch.codigo not in has:
            continue
        for d in ch.destino:
            if ch.tipo == "segregacion" and not _joins(ch, d, munis, first):
                continue
            parent[find(d)] = find(ch.codigo)
    groups: dict[str, list[str]] = defaultdict(list)
    for c in sorted(parent):
        groups[find(c)].append(c)
    return list(groups.values())


def units_of(data: dict, map_codes: list[str], names: dict[str, str]) -> list[dict]:
    """The units of the lens: each own unit (a numeric total in both years, MIN_FIRMS or more in the first), then the
    rest of each province that has one. A unit: {province, own, members (map codes), codes (an own unit's DIRCE codes),
    name, total: [first, last], groups: {g: [first, last] or reason}} with reason SECRET or None (not published), the
    first and last years of the interim."""
    years, munis = data["years"], data["municipalities"]
    k0, k1 = 0, len(years) - 1
    on_map = set(map_codes)
    own, taken = [], set()
    for codes in joined_codes(munis, on_map, years[0]):
        listed = [c for c in codes if c in munis]
        total = [_add([munis[c]["total"][k] for c in listed]) for k in (k0, k1)]
        if not (all(_num(t) for t in total) and total[0] >= MIN_FIRMS):
            continue
        members = sorted(c for c in codes if c in on_map)
        if not members:
            raise ValueError(f"empresas: codes {codes} with figures and no municipality on the map")
        groups = {}
        for g in PARTS:
            cells = [_add([munis[c][g][k] for c in listed]) for k in (k0, k1)]
            groups[g] = cells if all(_num(x) for x in cells) else (SECRET if SECRET in cells else None)
        own.append({"province": members[0][:2], "own": True, "members": members, "codes": listed,
                    "name": and_list([names[c] for c in members]) if len(members) > 1 else names[members[0]],
                    "total": total, "groups": groups})
        taken.update(members)
    units = sorted(own, key=lambda u: u["members"][0])
    by_province: dict[str, list[dict]] = defaultdict(list)
    for u in units:
        by_province[u["province"]].append(u)
    for p in sorted(PROVINCES):
        members = sorted(c for c in map_codes if c[:2] == p and c not in taken)
        if not members:
            continue
        prov = data["provinces"][p]
        total = [prov["total"][k] - sum(u["total"][i] for u in by_province[p]) for i, k in enumerate((k0, k1))]
        groups = {}
        for g in PARTS:
            parts = [u["groups"][g] for u in by_province[p]]
            if all(isinstance(x, list) for x in parts):
                groups[g] = [prov[g][k] - sum(x[i] for x in parts) for i, k in enumerate((k0, k1))]
            else:
                groups[g] = SECRET if SECRET in parts else None
        units.append({"province": p, "own": False, "members": members,
                      "name": display_name(PROVINCES[p][1]), "total": total, "groups": groups})
    return units


def rate(unit: dict) -> float:
    """last ÷ first − 1."""
    return unit["total"][1] / unit["total"][0] - 1


def hex_values(units: list[dict], geoids: list[str], weights: list) -> list:
    """Per hex, the mean of its municipalities' rates weighted by their residents on it; None without residents."""
    of = {c: rate(u) for u in units for c in u["members"]}
    out = []
    for parts in weights:
        num = den = 0.0
        for k, p in parts:
            r = of.get(geoids[k])
            if r is not None and p > 0:
                num += p * r
                den += p
        out.append(round(num / den, DIGITS) if den else None)
    return out


# ------------------------------------------------------------------ texts


def _change(d: int, pct: float, first: str) -> Text:
    """«15.601 más que en 2023 (+5,5 %)»; «las mismas que en 2023 (0,0 %)»."""
    p = signed_pct(100 * pct, 1)
    if d == 0:
        return tr("las mismas que en {first} ({p})", "the same as in {first} ({p})").format(first=first, p=p)
    more = tr("{n} más que en {first} ({p})", "{n} more than in {first} ({p})")
    less = tr("{n} menos que en {first} ({p})", "{n} fewer than in {first} ({p})")
    return (more if d > 0 else less).format(n=abs(d), first=first, p=p)


UNKNOWN = {  # a group without a change: (own unit, the rest of a province) by reason
    SECRET: (tr("{g}: secreto estadístico", "{g}: statistical secrecy"),
             tr("{g}: sin cifra, por el secreto estadístico", "{g}: no figure, because of statistical secrecy")),
    None: (tr("{g}: sin dato", "{g}: no figure"),
           tr("{g}: sin cifra, porque un municipio con cifra propia no tiene sectores",
              "{g}: no figure, because a municipality with its own figure has no sectors")),
}
NO_GROUPS = {  # no group with a change, in one sentence: (own unit, the rest of a province) by reason, "both" if mixed
    SECRET: (tr("Sectores en secreto estadístico.", "Sectors under statistical secrecy."),
             tr("Sin cifra por sectores, por el secreto estadístico.", "No figure by sector, because of statistical "
                "secrecy.")),
    None: (tr("El INE no da sectores por debajo de 1.000 habitantes.", "INE gives no sectors below 1,000 inhabitants."),
           tr("Sin cifra por sectores, porque un municipio con cifra propia no los tiene.",
              "No figure by sector, because a municipality with its own figure has none.")),
    "both": (tr("Sectores en secreto estadístico o sin dato.", "Sectors under statistical secrecy or without a figure."),
             tr("Sin cifra por sectores, unos por el secreto estadístico y otros porque un municipio con cifra propia "
                "no los tiene.", "No figure by sector, some because of statistical secrecy and others because a "
                "municipality with its own figure has none.")),
}


def _groups_text(groups: dict, own: bool = True) -> Text:
    """«Industria −25; construcción +2066; …», a secret group as «industria: secreto estadístico». A rest of a province
    has no figure for a group where a unit of its province has none (its secret cells, or the sectors INE does not give
    under 1,000 inhabitants, cannot be taken off the province's). With no group known it is one sentence, so a hex of
    three units stays short on a phone."""
    if not any(isinstance(groups[g], list) for g in PARTS):
        reasons = {groups[g] for g in PARTS}
        return NO_GROUPS[reasons.pop() if len(reasons) == 1 else "both"][0 if own else 1]
    parts = [tr("{g} {d}", "{g} {d}").format(g=GROUP_NAMES[g], d=signed(v[1] - v[0])) if isinstance(v, list)
             else UNKNOWN[v][0 if own else 1].format(g=GROUP_NAMES[g]) for g, v in ((g, groups[g]) for g in PARTS)]
    return join_texts(parts, "; ").map(lambda s, lang: s[0].upper() + s[1:] + ".")


def unit_name(unit: dict) -> Text | str:
    """The unit as its line names it: the municipality, two joined by a segregation, or the rest of a province."""
    if unit["own"]:
        if len(unit["members"]) > 1:
            return tr("{name} (sumados: eran un solo municipio)", "{name} (added up: they were one municipality)"
                      ).format(name=unit["name"])
        return unit["name"]
    return tr("Resto de la provincia de {p} ({n} municipios sin cifra propia)",
              "Rest of the province of {p} ({n} municipalities without a figure of their own)"
              ).format(p=unit["name"], n=len(unit["members"]))


def line(unit: dict, first: int, last: int) -> Text:
    """«Madrid: 297.693 empresas activas a 1 de enero de 2025, 15.601 más que en 2023 (+5,5 %). Industria −25; …»"""
    a, b = unit["total"]
    head = tr("{name}: {n} empresas activas a 1 de enero de {last}, {change}.",
              "{name}: {n} active businesses on 1 January {last}, {change}.").format(
        name=unit_name(unit), n=b, last=str(last), change=_change(b - a, rate(unit), str(first)))
    return head + " " + _groups_text(unit["groups"], unit["own"])


def headline(spain: dict) -> list[Text]:
    """The advisor's sentences, one rounded figure each (A128/A129): Spain's change since the first year, the group
    that moved most the same way, and the one that moved most the other way, if any."""
    first = str(spain["first"])
    d = spain["total"][1] - spain["total"][0]
    gained = tr("Desde {first} España ha ganado {n} empresas.", "Since {first} Spain has gained {n} businesses.")
    lost = tr("Desde {first} España ha perdido {n} empresas.", "Since {first} Spain has lost {n} businesses.")
    out = [(gained if d >= 0 else lost).map(
        lambda s, lang: s.format(first=first, n=rounded(abs(d), lang, feminine=True)))]
    moves = {g: v[1] - v[0] for g, v in spain["groups"].items()}
    same = max((g for g in PARTS if moves[g] * d > 0), key=lambda g: abs(moves[g]), default=None)
    other = max((g for g in PARTS if moves[g] * d < 0), key=lambda g: abs(moves[g]), default=None)
    for g in (same, other):
        if g is None:
            continue
        subject, verb = SUBJECTS[g]
        did = tr("ganado", "gained") if moves[g] > 0 else tr("perdido", "lost")
        out.append(Text(**{lang: f"{subject[lang]} {verb[lang]} {did[lang]} {rounded(abs(moves[g]), lang, feminine=True)}."
                           for lang in ("es", "en")}))
    return out


NOTE = tr("Cuenta cada empresa en el municipio de su sede, y es el saldo: las que hay menos las que había, no cuántas "
          "abrieron y cerraron.",
          "Each business counts where its head office is, and this is the net change: those there now minus those "
          "there before, not how many opened and closed.")


def notes(first: int) -> dict[str, Text]:
    """The advisor's notes: the series break, the head office, the net change and what INE leaves out."""
    y = str(first)
    return {
        "break": tr("El INE avisa de que las cifras anteriores al 1 de enero de {y} no se pueden comparar con las "
                    "siguientes: ese año aplicó el reglamento europeo de estadísticas de empresas (2019/2152). Por eso "
                    "todo empieza en {y}.",
                    "INE warns that the figures before 1 January {y} cannot be compared with the later ones: that year "
                    "it applied the European business statistics regulation (2019/2152). That is why everything starts "
                    "in {y}.").format(y=y),
        "seat": tr("Una empresa cuenta en el municipio de su sede, aunque tenga tiendas o fábricas en otros: una cadena "
                   "o un cambio de sede mueven la cifra de una ciudad sin que cambie nada en la calle.",
                   "A business counts in the municipality of its head office, even with shops or plants elsewhere: a "
                   "chain or a move of head office shifts a city's figure while nothing changes on the street."),
        "net": tr("Es un saldo entre dos recuentos a 1 de enero, no cuántas empresas abrieron ni cuántas cerraron.",
                  "It is the difference between two counts on 1 January, not how many businesses opened or closed."),
        "scope": tr("No entran la agricultura, la pesca, la administración pública ni los hogares que emplean a "
                    "alguien.", "Agriculture, fishing, public administration and households as employers are left "
                    "out."),
    }


def median_change(data: dict, lo: int, hi: int) -> float:
    """The median of |last ÷ first − 1| over the lens's window for the DIRCE codes with a numeric total in both years
    and lo to hi − 1 enterprises in the first (E698 quotes it by size; the description quotes SMALL)."""
    k1 = len(data["years"]) - 1
    rates = sorted(abs(m["total"][k1] / m["total"][0] - 1) for m in data["municipalities"].values()
                   if _num(m["total"][0]) and _num(m["total"][k1]) and lo <= m["total"][0] < hi)
    if not rates:
        raise ValueError(f"empresas: no municipality with {lo} to {hi - 1} businesses in the first year")
    n = len(rates)
    return rates[n // 2] if n % 2 else (rates[n // 2 - 1] + rates[n // 2]) / 2


def description(data: dict, units: list[dict]) -> Text:
    first, last = data["years"][0], data["years"][-1]
    own = [u for u in units if u["own"]]
    median = median_change(data, *SMALL)
    share = sum(u["total"][0] for u in own) / data["spain"]["total"][0]
    before = data.get("before")
    example: Text | str = ""
    if before:
        example = tr(" España tenía {a} empresas a 1 de enero de {y} y {b} un año después, ya con el método nuevo.",
                     " Spain had {a} businesses on 1 January {y} and {b} a year later, with the new method.").format(
            a=before["total"], y=str(before["year"]), b=data["spain"]["total"][0])
    return tr(
        "Empresas activas a 1 de enero de {last} frente a las del 1 de enero de {first}, en porcentaje (INE, "
        "Directorio Central de Empresas, tabla 4721). Empieza en {first} porque el INE avisa de una ruptura de serie: "
        "ese año aplicó el reglamento europeo de estadísticas de empresas, y los años anteriores no se pueden "
        "comparar.{example} Cada empresa cuenta en el municipio de su sede. Entran todas las actividades salvo la "
        "agricultura, la pesca, la administración pública y los hogares que emplean a alguien. Los {n} municipios con "
        "{min} empresas o más en {first} tienen su propia cifra ({share} de las empresas); los demás de cada "
        "provincia van juntos en el resto de la provincia, que es el total de la provincia menos esos municipios y "
        "por eso incluye también los que el INE da como secreto estadístico. Con menos empresas, el cambio sería sobre "
        "todo azar: la mediana del cambio, en valor absoluto, es del {median} entre {lo} y {hi} empresas. Un hexágono muestra la media de sus "
        "municipios ponderada por sus residentes. La escala es simétrica, la misma distancia hacia la pérdida (marrón) "
        "que hacia la ganancia (verde azulado); los valores de fuera se pintan con los colores de los extremos.",
        "Active businesses on 1 January {last} against 1 January {first}, in per cent (INE, Directorio Central de "
        "Empresas, table 4721). It starts in {first} because INE warns of a break in the series: that year it "
        "applied the European business statistics regulation, and earlier years cannot be compared.{example} Each "
        "business counts in the municipality of its head office. Every activity is in except agriculture, fishing, "
        "public administration and households as employers. The {n} municipalities with {min} businesses or more in "
        "{first} have their own figure ({share} of businesses); the others of each province are pooled into the rest "
        "of the province, which is the province's total minus those municipalities and so also holds the ones INE "
        "marks as statistical secrecy. With fewer businesses the change would be mostly chance: the median change, in "
        "absolute value, is {median} between {lo} and {hi} businesses. A hex shows the mean of its municipalities weighted by their residents. "
        "The scale is symmetric, as far towards loss (brown) as towards gain (teal); values beyond are drawn at the "
        "end colours.").format(
        first=str(first), last=str(last), example=example, n=sum(len(u["members"]) for u in own), min=MIN_FIRMS,
        share=tr(f"{share * 100:.0f} %", f"{share * 100:.0f}%"), lo=SMALL[0], hi=SMALL[1] - 1,
        median=pct_of(100 * median, 1))


# ------------------------------------------------------------------ outputs


def span(series: list, years: list[int]) -> list[int]:
    """[first, last] of a series over `years`."""
    return [series[0], series[len(years) - 1]]


def doc(data: dict, sources: list[str] = SOURCES) -> dict:
    """web/data/empresas.json: Spain's and each province's figures, first and last year, for the Economy advisor."""
    years = data["years"]
    first, last = years[0], years[-1]
    block = lambda b: {"total": span(b["total"], years), "groups": {g: span(b[g], years) for g in PARTS}}  # noqa: E731
    spain = block(data["spain"]) | {"services": {g: span(data["spain"][g], years) for g in SERVICE_GROUPS}}
    return {
        "version": VERSION, "sources": sources, "vintage": tr(f"1 de enero de {last}", f"1 January {last}"),
        "first": first, "last": last, "spain": spain,
        "provinces": {p: block(data["provinces"][p]) for p in sorted(data["provinces"])},
        "headline": headline({"first": first, **spain}), "notes": notes(first),
        "names": {"groups": {g: GROUP_NAMES[g] for g in PARTS}, "services": SERVICE_NAMES},
        "credit": tr("Elaboración propia con datos del INE (DIRCE, tabla 4721).",
                     "Own work with INE data (DIRCE, table 4721)."),
        "links": LINKS,
    }


def lens(data: dict, names: dict[str, str], world: dict, weights: list) -> tuple[dict, dict]:
    """The lens and its places_from file."""
    from .spain_migration import cell_units, shared_domain  # spain_migration imports spain, which imports this module

    geoids = world["counties"]
    years = data["years"]
    first, last = years[0], years[-1]
    units = units_of(data, geoids, names)
    index = {c: k for k, u in enumerate(units) for c in u["members"]}
    values = hex_values(units, geoids, weights)
    spain_rate = data["spain"]["total"][-1] / data["spain"]["total"][0] - 1
    own_rates = {u["members"][0]: rate(u) for u in units if u["own"] and len(u["members"]) == 1}
    out = {
        "id": LENS, "group": "prosperity", "name": tr("Saldo de empresas", "Net change in businesses"),
        "heading": tr("Saldo de empresas · {first}-{last}", "Net change in businesses · {first}-{last}").format(
            first=str(first), last=str(last)),
        "icon": "i-retail", "emoji": "🏪",
        "unit": tr("cambio en las empresas activas desde el 1 de enero de {first}",
                   "change in active businesses since 1 January {first}").format(first=str(first)),
        "format": "signed_pct", "decimals": 1, "scale": "linear", "domain": shared_domain([values], world["owner"]),
        "ramp": RAMP, "higher_is": "neutral", "source": SOURCE, "touch_details": True, "places_from": PLACES,
        "note": NOTE, "description": description(data, units),
        **national(spain_rate, "source", DIGITS), "values": values,
        "units": unit_figures("municipality", own_rates, DIGITS),
    }
    lines = [line(u, first, last) for u in units]
    return out, places_file(lines, cell_units(weights, geoids, index))


def build(padron: dict, world: dict, weights: list) -> tuple[list[dict], dict[str, dict]]:
    """[the lens] and the web data files (FILES) by name."""
    data = load_interim(SOURCE)
    names = {code: m["display"] for code, m in padron["municipalities"].items()}
    names |= {c: m["name"] for c, m in data["municipalities"].items() if c not in names}
    out, places = lens(data, names, world, weights)
    shown = doc(data)
    s = shown["spain"]["total"]
    print(f"    businesses {shown['first']}-{shown['last']}: Spain {s[0]} → {s[1]}; "
          f"{len(out['units']['values'])} municipalities with their own change, domain {out['domain']}")
    return [out], {FILE: shown, PLACES: places}


# ------------------------------------------------------------------ check


def unit_problems(units: list[dict], data: dict) -> list[str]:
    """What breaks the units' rules: an own unit under MIN_FIRMS, a code with a numeric total in both years and
    MIN_FIRMS or more in the first that is in no own unit (a parent merged with a child that was already apart), or a
    province whose units do not add up to its total in both years."""
    bad = [f"own unit {u['members']} has {u['total'][0]} businesses, under {MIN_FIRMS}"
           for u in units if u["own"] and u["total"][0] < MIN_FIRMS]
    k1 = len(data["years"]) - 1
    owned = {c for u in units if u["own"] for c in u["codes"]}
    bad += [f"{c} has {m['total'][0]} businesses in both years and no figure of its own"
            for c, m in sorted(data["municipalities"].items())
            if c not in owned and _num(m["total"][0]) and _num(m["total"][k1]) and m["total"][0] >= MIN_FIRMS]
    for p, prov in sorted(data["provinces"].items()):
        added = [sum(u["total"][i] for u in units if u["province"] == p) for i in (0, 1)]
        if added != [prov["total"][0], prov["total"][k1]]:
            bad.append(f"province {p}: units add up to {added}, the province has {span(prov['total'], data['years'])}")
    return bad


def doc_problems(shown: dict, data: dict | None = None) -> list[str]:
    """What breaks empresas.json's rules: provinces that do not add up to Spain, a headline sentence that fails the
    game-copy rules, a missing note; with the interim, a `last` that is not its last year."""
    bad = []
    for k in (0, 1):
        added = sum(p["total"][k] for p in shown["provinces"].values())
        if added != shown["spain"]["total"][k]:
            bad.append(f"provinces add up to {added}, Spain has {shown['spain']['total'][k]}")
        for g in PARTS:
            if sum(p["groups"][g][k] for p in shown["provinces"].values()) != shown["spain"]["groups"][g][k]:
                bad.append(f"provinces' {g} do not add up to Spain's")
    for lang in ("es", "en"):
        for text in shown.get("headline") or [None]:
            s = (text or {}).get(lang) if isinstance(text, dict) else None
            if not s:
                bad.append(f"headline without {lang}")
            elif problems := headline_problems(s, lang) + web_problems(s, lang):
                bad.append(f"headline {s!r}: {problems}")
        for key in ("break", "seat", "net", "scope"):
            if not (shown.get("notes", {}).get(key) or {}).get(lang):
                bad.append(f"note {key} without {lang}")
    if data is not None and shown.get("last") != data["years"][-1]:
        bad.append(f"last is {shown.get('last')}, the interim's last year is {data['years'][-1]}")
    return bad


def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes()))


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has the lens as a signed change on a symmetric scale with Spain's own figure, empresas.json follows
    its rules, the files stay within BUDGET in each language; on the country's own map, the units built again from
    the interim keep their rules and the file matches it. Nothing to check on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    lenses = lens_files.load(web, optional=True)
    if lenses is None:
        return [("NOTE", "businesses lens: no lenses.json yet")]
    lens_ = next((l for l in lenses["lenses"] if l["id"] == LENS), None)
    if lens_ is None:
        return [("FAIL", f"businesses lens: lens {LENS} missing")]
    bad = []
    if lens_.get("format") != "signed_pct":
        bad.append(f"format {lens_.get('format')!r}, not signed_pct")
    d = lens_.get("domain") or [0, 0]
    if d[0] != -d[1] or d[1] <= 0:
        bad.append(f"domain {d} is not symmetric")
    if not (web / f"{FILE}.json").exists():
        return [("FAIL", f"businesses lens: no {FILE}.json")]
    shown = read_web(web, f"{FILE}.json", ("es", "en"))
    s = shown["spain"]["total"]
    if lens_.get("national") != round(s[1] / s[0] - 1, DIGITS) or lens_.get("national_basis") != "source":
        bad.append(f"national {lens_.get('national')} is not Spain's row ({s})")
    own = web.resolve() == store_web_dir().resolve() and (interim_dir() / f"{SOURCE}.json").exists()
    data = load_interim(SOURCE) if own else None
    bad += doc_problems(shown, data)
    if data is not None:
        world = json.loads((web / "world.json").read_text())
        codes = [c["geoid"] for c in world["counties"]]
        names = {c: m["name"] for c, m in data["municipalities"].items()} | {c["geoid"]: c["name"] for c in world["counties"]}
        bad += unit_problems(units_of(data, codes, names), data)
        if shown["spain"] != doc(data)["spain"] or shown["provinces"] != doc(data)["provinces"]:
            bad.append(f"{FILE}.json differs from the interim")
    for name, limit in BUDGET.items():
        for suffix in ("", ".en"):
            path = web / f"{name}{suffix}.json"
            if not path.exists():
                bad.append(f"no {path.name}")
            elif (size := _gz(path)) > limit:
                bad.append(f"{path.name} is {size} bytes gzipped, over {limit}")
    if bad:
        return [("FAIL", f"businesses lens: {m}") for m in bad]
    return [("PASS", f"businesses lens: {shown['first']}-{shown['last']}, Spain {s[0]} → {s[1]}, domain {d}")]

"""First names on Spain's map: what parents call their babies, year by year, and what people living today were called in
each decade (sources/es/ine_nombres.py; DECISIONS A248, E548-E551).

Two categorical lenses in the group "people", both opening the panel «Modas de nombres» (web/js/ext/nombres):

* `nombre_bebes`: each hex takes its community's most given name of the year and sex (INE publishes newborns' names by
  community, nothing finer). A name keeps one colour across every year, so playing the years shows a trend: the names
  that ever lead two or more communities in one year get a colour each, the one with the most (year, community) leads
  the quietest. A first place shared by two names is «Empate en cabeza»; a name that never leads two communities in a
  year is «Encabeza solo aquí», and the tooltip names it. A list INE's file gets wrong (ERRATA of the source) is null.
* `nombre_decada`: each hex takes the most frequent name of the people living in Spain on 1 January who were born in its
  province in the period, by sex. Colours go per view (period and sex): too many names lead somewhere over the eleven
  periods for one colour each.

lenses.json holds the default view of each (the latest year's boys; the 2010s' men: boys first is INE's order and our
convention, the 2010s the latest complete decade); nombres_bebes.json and nombres_decadas.json hold every view and the
lists, and load when the panel opens. Both name tables are indexes, so a name is written once per file. nombres_decadas
also holds the candidates of the game «¿De qué década?»: for each period and sex, the fifteen names of Spain's fifty with
the highest score, the name's ‰ in the period ÷ its highest ‰ in any other period, where a period it is not in the fifty
of counts its fiftieth's ‰ (so the score is a lower bound). The score is our convention (E550).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..check import cell_values
from ..core.lang import Text, and_list, tr
from ..core.store import load_interim_payload, write_web
from ..countries import active
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES, COMMUNITY_OF, PROVINCES
from . import lens_files
from .spain_apellidos import LEADER_COLORS, LEADER_QUIET, province_codes
from .texts_es import vintage as vintage_text

SOURCES = ["ine_nombres_nacidos", "ine_nombres_decada"]
BABIES, DECADES = SOURCES
REQUIRES = SOURCES
FILE_BABIES, FILE_DECADES = "nombres_bebes", "nombres_decadas"
PRODUCES = [f"{FILE_BABIES}.json", f"{FILE_DECADES}.json"]
COUNTRIES = ("es",)

BABY_LENS, DECADE_LENS = "nombre_bebes", "nombre_decada"
LENS_IDS = (BABY_LENS, DECADE_LENS)
SEXES = ("m", "f")
DEFAULT_SEX = "m"  # boys first, INE's order: our convention
DEFAULT_PERIOD = "2010"  # the latest complete decade
QUIZ_N = 15  # candidates of «¿De qué década?» per period and sex
SPY_NAMES = 5  # names per sex a community's spies take in the Unciv mod
PERMILLE_SCALE = 10  # ‰ stored as whole tenths
PROVINCE_KEEP = 10  # names kept of the twenty INE publishes per province of birth (the file's size: E549)
# The surnames' palette (quiet first, Okabe-Ito, Paul Tol's muted) and two more of Tol's muted: fourteen boys' names lead
# two or more communities in some year between 2000 and 2025.
PALETTE = [LEADER_QUIET] + LEADER_COLORS + ["#332288", "#88ccee"]
TIE, SINGLE = "tie", "single"
TIE_COLOR, SINGLE_COLOR = "#5f574c", "#ece5d6"  # a dark and a pale neutral, apart from every name's colour

ORIGIN_BABIES = tr(" Fuente: elaboración propia con datos extraídos del sitio web del INE (www.ine.es), Estadística de "
                   "nacimientos {a}-{b}.",
                   " Source: own work with data taken from the INE website (www.ine.es), Vital Statistics of births "
                   "{a}-{b}.")
ORIGIN_DECADES = tr(" Fuente: elaboración propia con datos extraídos del sitio web del INE (www.ine.es), Censo anual de "
                    "población a 1 de enero de {year}.",
                    " Source: own work with data taken from the INE website (www.ine.es), Annual Population Census on 1 "
                    "January {year}.")
SEX_WORDS = {"m": tr("niños", "boys"), "f": tr("niñas", "girls")}
DECADE_HEADINGS = {"m": tr("Nombre más frecuente, hombres nacidos en {p}", "Most frequent name, men born in {p}"),
                   "f": tr("Nombre más frecuente, mujeres nacidas en {p}", "Most frequent name, women born in {p}")}
TIE_NAME, SINGLE_NAME = tr("Empate en cabeza", "Tied for first"), tr("Encabeza solo aquí", "Leads only here")
TIE_DESCRIPTION = tr("Dos o más nombres comparten el primer puesto", "Two or more names share first place")
SINGLE_DESCRIPTION = tr("Un nombre que ese año no encabeza ninguna otra comunidad; el recuadro dice cuál",
                        "A name that leads no other community that year; the tooltip says which")
NO_LIST = tr("El fichero del INE no trae este dato", "INE's file does not have this figure")


def interim(source: str) -> dict:
    payload = load_interim_payload(source)
    return {**payload["data"], "vintage": payload["vintage"]}


class Names:
    """A name table: each name once, in the order first added."""

    def __init__(self):
        self.names: list[str] = []
        self.index: dict[str, int] = {}

    def __call__(self, name: str) -> int:
        if name not in self.index:
            self.index[name] = len(self.names)
            self.names.append(name)
        return self.index[name]


def leader(top: list[list] | None):
    """A list's first place: its name, ("tie", [names]) when two or more share the first count, or None without a list.
    A list without counts (INE left them blank) leads with its first name, in INE's order."""
    if not top:
        return None
    first = top[0][1]
    tied = [n for n, c, *_ in top if first is not None and c == first]
    return (TIE, tied) if len(tied) > 1 else top[0][0]


def palette_order(leads: Counter, what: str) -> list[str]:
    """Names by their leads, then alphabetically; fails past the palette."""
    order = sorted(leads, key=lambda s: (-leads[s], s))
    if len(order) > len(PALETTE):
        raise ValueError(f"names: {len(order)} names to colour in {what}, the palette has {len(PALETTE)}")
    return order


def name_categories(order: list[str], leads: Counter, unit: Text) -> list[dict]:
    """One category per coloured name, then the tie and «leads only here»."""
    cats = [{"id": s.lower(), "name": s, "color": PALETTE[k], "kind": "name",
             "description": tr("Encabeza {n} {u}", "Leads {n} {u}").format(n=leads[s], u=unit)}
            for k, s in enumerate(order)]
    return cats + [{"id": "empate", "name": TIE_NAME, "color": TIE_COLOR, "kind": TIE, "description": TIE_DESCRIPTION},
                   {"id": "solo", "name": SINGLE_NAME, "color": SINGLE_COLOR, "kind": SINGLE,
                    "description": SINGLE_DESCRIPTION}]


def view_values(leaders: dict[str, object], cats: list[dict]) -> dict[str, int | None]:
    """{unit code: category index} of one view's leaders."""
    index = {c["name"]: k for k, c in enumerate(cats) if c["kind"] == "name"}
    tie, single = len(cats) - 2, len(cats) - 1
    out = {}
    for code, lead in leaders.items():
        if lead is None:
            out[code] = None
        elif isinstance(lead, tuple):
            out[code] = tie
        else:
            out[code] = index.get(lead, single)
    return out


# --- newborns --------------------------------------------------------------------------------------------------------

def baby_leaders(data: dict) -> dict[tuple[int, str], dict[str, object]]:
    """{(year, sex): {community: leader}}."""
    return {(y, sex): {code: leader(c[sex]["top"]) for code, c in data["communities"][str(y)].items()}
            for y in data["years"] for sex in SEXES}


def baby_colours(data: dict) -> dict[str, tuple[list[str], Counter]]:
    """{sex: (the names with a colour of their own, in palette order; their (year, community) leads)}: the names that
    lead two or more communities in some year."""
    out = {}
    views = baby_leaders(data)
    for sex in SEXES:
        leads, wide = Counter(), set()
        for y in data["years"]:
            per = Counter(l for l in views[(y, sex)].values() if isinstance(l, str))
            leads.update(per)
            wide |= {n for n, k in per.items() if k > 1}
        out[sex] = (palette_order(Counter({n: leads[n] for n in wide}), f"newborn {sex}"), leads)
    return out


def babies_doc(data: dict) -> dict:
    """nombres_bebes.json from the interim (docs/DATA_CONTRACTS.md)."""
    names = Names()
    colours = baby_colours(data)
    for sex in SEXES:  # the coloured names first, so the categories' names are the table's first
        for n in colours[sex][0]:
            names(n)
    spain, comms = {}, {}
    for y in map(str, data["years"]):
        spain[y] = {sex: {"total": v["total"], "top": [[names(n), c] for n, c in v["top"]]}
                    for sex, v in data["spain"][y].items()}
        comms[y] = {code: {sex: {"total": v["total"], "top": None if v["top"] is None else
                                 [[names(n), c] for n, c in v["top"]]} for sex, v in c.items()}
                    for code, c in data["communities"][y].items()}
    cats = {sex: name_categories(colours[sex][0], colours[sex][1], tr("veces una comunidad entre 2000 y {y}",
                                                                      "communities over 2000-{y}").format(
        y=data["years"][-1])) for sex in SEXES}
    views = {f"{y}-{sex}": view_values(lead, cats[sex]) for (y, sex), lead in baby_leaders(data).items()}
    return {"vintage": vintage_text(data["vintage"]), "source": BABIES, "years": data["years"],
            "status": data["status"], "names": names.names, "spain": spain, "communities": comms,
            "errata": data["errata"], "community_names": {c: COMMUNITY_NAMES[c] for c in COMMUNITIES},
            "community_provinces": {c: provs for c, (_, provs) in COMMUNITIES.items()},
            "categories": cats, "views": views}


def spy_names(data: dict, code: str, n: int = SPY_NAMES) -> list[str]:
    """The n most given names to boys and then to girls in community `code` in the latest year, as INE writes them."""
    c = data["communities"][str(data["years"][-1])][code]
    return [name for sex in SEXES for name, _ in (c[sex]["top"] or [])[:n]]


# --- names by period of birth ----------------------------------------------------------------------------------------

def decade_view(data: dict, pid: str, sex: str) -> tuple[list[dict], dict[str, int | None]]:
    """A period and sex: its categories (names leading two or more provinces, then tie and single) and values."""
    leaders = {code: leader(p[sex][pid]["top"]) for code, p in data["provinces"].items()}
    per = Counter(l for l in leaders.values() if isinstance(l, str))
    order = palette_order(Counter({n: k for n, k in per.items() if k > 1}), f"{pid} {sex}")
    cats = name_categories(order, per, tr("provincias", "provinces"))
    return cats, view_values(leaders, cats)


def quiz_candidates(spain: dict[str, dict], pid: str) -> list[tuple[str, float]]:
    """The QUIZ_N names of Spain's fifty of period `pid` with the highest score (its ‰ there ÷ its highest ‰ in another
    period, the fiftieth's ‰ where it is not in that period's fifty): [(name, score)], highest first, then by name."""
    out = []
    for n, _, pm in spain[pid]["top"]:
        other = max(next((r[2] for r in v["top"] if r[0] == n), v["top"][-1][2]) for q, v in spain.items() if q != pid)
        out.append((n, pm / other))
    return sorted(out, key=lambda x: (-x[1], x[0]))[:QUIZ_N]


def decades_doc(data: dict) -> dict:
    """nombres_decadas.json from the interim (docs/DATA_CONTRACTS.md)."""
    names = Names()
    def ranked(r: dict, keep: int | None = None) -> dict:
        return {"cohort": r["cohort"], "top": [[names(n), c, round(pm * PERMILLE_SCALE)] for n, c, pm in r["top"][:keep]]}

    ids = [p["id"] for p in data["periods"]]
    views, quiz = {}, {}
    for pid in ids:
        for sex in SEXES:
            cats, values = decade_view(data, pid, sex)
            for c in cats:
                if c["kind"] == "name":
                    names(c["name"])
            views[f"{pid}-{sex}"] = {"categories": cats, "by_province": values}
            quiz[f"{pid}-{sex}"] = [[names(n), round(s * 1000)] for n, s in quiz_candidates(data["spain"][sex], pid)]
    return {"vintage": vintage_text(data["vintage"]), "source": DECADES, "date": data["date"], "periods": data["periods"],
            "spain": {sex: {pid: ranked(v) for pid, v in by.items()} for sex, by in data["spain"].items()},
            "provinces": {code: {sex: {pid: ranked(v, PROVINCE_KEEP) for pid, v in by.items()} for sex, by in p.items()}
                          for code, p in data["provinces"].items()},
            "abroad": {sex: {pid: ranked(v, PROVINCE_KEEP) for pid, v in by.items()} for sex, by in data["abroad"].items()},
            "views": views, "quiz": quiz, "names": names.names}


# --- the lenses ------------------------------------------------------------------------------------------------------

def period_text(period: dict) -> Text:
    """«antes de 1930», «los años 70», «2020-2024»."""
    if "from" not in period:
        return tr("antes de {y}", "before {y}").format(y=str(period["to"] + 1))
    if period["to"] - period["from"] != 9:
        return tr("{a}-{b}", "{a}-{b}").format(a=str(period["from"]), b=str(period["to"]))
    return tr("los años {d}", "the {d}s").format(d=str(period["from"]))


def lenses(world: dict, babies: dict | None = None, decades: dict | None = None) -> list[dict]:
    """The two lenses on their default views. `babies` and `decades` are the interims (loaded when omitted)."""
    babies = interim(BABIES) if babies is None else babies
    decades = interim(DECADES) if decades is None else decades
    b, d = babies_doc(babies), decades_doc(decades)
    codes = province_codes(world)
    owner = world["owner"]
    year = b["years"][-1]
    view_b, view_d = b["views"][f"{year}-{DEFAULT_SEX}"], d["views"][f"{DEFAULT_PERIOD}-{DEFAULT_SEX}"]
    per_cell = lambda f: [f(codes[o]) if o >= 0 else None for o in owner]  # spain.py writes them per province
    period = next(p for p in decades["periods"] if p["id"] == DEFAULT_PERIOD)
    common = {"group": "people", "icon": "l-surname", "touch_details": True, "higher_is": "neutral", "format": "category",
              "scale": "linear", "values_by": "state", "hide_empty": True}
    cats_b, cats_d = b["categories"][DEFAULT_SEX], view_d["categories"]
    return [{
        "id": BABY_LENS, "name": tr("Nombres de bebés", "Baby names"), "emoji": "👶", "source": BABIES, **common,
        "heading": tr("Nombre más puesto a los {s}, {y}", "Most given name, {s}, {y}").format(
            s=SEX_WORDS[DEFAULT_SEX], y=str(year)),
        "unit": tr("nombre más puesto a los nacidos de la comunidad", "the name most given to the community's babies"),
        "categories": cats_b, "ramp": [c["color"] for c in cats_b], "domain": [0, len(cats_b) - 1],
        "null_label": NO_LIST,
        "description": tr(
            "El nombre que más se puso a los niños o a las niñas nacidos en cada comunidad, año a año desde {a}. El INE "
            "lo publica por comunidad, no por provincia, así que todas las provincias de una comunidad llevan el mismo. "
            "Cada nombre conserva su color todos los años; los que nunca encabezan más de una comunidad salen como "
            "«Encabeza solo aquí». En el panel se eligen el año y el sexo. {p} son datos provisionales del INE.",
            "The name most given to the boys or the girls born in each community, year by year since {a}. INE publishes "
            "it by community, not by province, so every province of a community shows the same. Each name keeps its "
            "colour every year; those that never lead more than one community show as «Leads only here». The panel "
            "picks the year and the sex. {p} are INE's provisional figures.").format(
            a=str(b["years"][0]), p=and_list(sorted(k for k, v in b["status"].items() if v == "provisional")))
        + ORIGIN_BABIES.format(a=str(b["years"][0]), b=str(year)),
        "values": per_cell(lambda code: view_b[COMMUNITY_OF[code]]),
    }, {
        "id": DECADE_LENS, "name": tr("Nombres por década", "Names by decade"), "emoji": "🗓️", "source": DECADES,
        **common,
        "heading": DECADE_HEADINGS[DEFAULT_SEX].format(p=period_text(period)),
        "unit": tr("nombre más frecuente de quienes nacieron en la provincia", "the most frequent name of those born in "
                   "the province"),
        "categories": cats_d, "ramp": [c["color"] for c in cats_d], "domain": [0, len(cats_d) - 1],
        "null_label": tr("Sin dato", "No data"),
        "description": tr(
            "El nombre más frecuente de quienes viven hoy en España y nacieron en esa provincia en esa década, por sexo. "
            "Son los que siguen vivos y empadronados el {date}, no los nacidos de entonces. Los nacidos en el extranjero "
            "salen en el panel, no en el mapa. En el panel se eligen la década y el sexo.",
            "The most frequent name of those who live in Spain today and were born in that province in that decade, by "
            "sex. They are the people still alive and resident on {date}, not the births of the time. Those born "
            "abroad are in the panel, not on the map. The panel picks the decade and the sex.").format(
            date=tr("1 de enero de {y}", "1 January {y}").format(y=d["date"][:4]))
        + ORIGIN_DECADES.format(year=d["date"][:4]),
        "values": per_cell(lambda code: view_d["by_province"][code]),
    }]


def build() -> None:
    babies, decades = interim(BABIES), interim(DECADES)
    b, d = babies_doc(babies), decades_doc(decades)
    write_web(f"{FILE_BABIES}.json", b)
    write_web(f"{FILE_DECADES}.json", d)
    widest = max(len([c for c in v["categories"] if c["kind"] == "name"]) for v in d["views"].values())
    print(f"    newborn names {b['years'][0]}-{b['years'][-1]}: coloured "
          + ", ".join(f"{s} {len([c for c in b['categories'][s] if c['kind'] == 'name'])}" for s in SEXES)
          + f"; {len(b['errata'])} errata; decades: {len(d['periods'])} periods, at most {widest} names per view")


# --- check -----------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """Both files and lenses: every hex of each lens carries its unit's value of the default view, the categories fit
    the palette, each view covers its 19 communities or 52 provinces, the years run without a gap, the name tables
    hold every index, and the game has its fifteen candidates per period and sex. A NOTE without the files."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    paths = [web / f for f in PRODUCES]
    if not all(p.exists() for p in paths):
        return [("NOTE", f"names: no {' or '.join(PRODUCES)} (run fetch and process {' and '.join(SOURCES)})")]
    b, d = (json.loads(p.read_text()) for p in paths)
    by_id = lens_files.lenses_by_id(web)
    if missing := [i for i in LENS_IDS if i not in by_id]:
        return [("FAIL", f"names: lenses.json lacks {', '.join(missing)}")]
    world = json.loads((web / "world.json").read_text())
    codes, owner = province_codes(world), world["owner"]
    bad = []
    years = b["years"]
    if years != list(range(years[0], years[0] + len(years))):
        bad.append(f"{FILE_BABIES}: years with a gap {years}")
    for key, view in b["views"].items():
        if sorted(view) != sorted(COMMUNITIES):
            bad.append(f"{FILE_BABIES} {key}: {len(view)} communities")
    for sex, cats in b["categories"].items():
        if len(cats) - 2 > len(PALETTE):
            bad.append(f"{FILE_BABIES} {sex}: {len(cats) - 2} coloured names")
    n_b, n_d = len(b["names"]), len(d["names"])
    idx_b = [i for y in b["spain"].values() for s in y.values() for i, _ in s["top"]] + [
        i for y in b["communities"].values() for c in y.values() for s in c.values() for i, _ in (s["top"] or [])]
    if any(not 0 <= i < n_b for i in idx_b):
        bad.append(f"{FILE_BABIES}: a name index outside its table")
    for key, view in d["views"].items():
        if sorted(view["by_province"]) != sorted(PROVINCES):
            bad.append(f"{FILE_DECADES} {key}: {len(view['by_province'])} provinces")
        if len(view["categories"]) - 2 > len(PALETTE):
            bad.append(f"{FILE_DECADES} {key}: {len(view['categories']) - 2} coloured names")
    pairs = {f"{p['id']}-{s}" for p in d["periods"] for s in SEXES}
    if set(d["quiz"]) != pairs or any(len(v) != QUIZ_N for v in d["quiz"].values()):
        bad.append(f"{FILE_DECADES}: the game needs {QUIZ_N} candidates for each of {len(pairs)} periods and sexes")
    if any(not 0 <= i < n_d for v in d["quiz"].values() for i, _ in v):
        bad.append(f"{FILE_DECADES}: a name index outside its table")
    want = {BABY_LENS: lambda code: b["views"][f"{years[-1]}-{DEFAULT_SEX}"][COMMUNITY_OF[code]],
            DECADE_LENS: lambda code: d["views"][f"{DEFAULT_PERIOD}-{DEFAULT_SEX}"]["by_province"][code]}
    for lid, f in want.items():
        lens = by_id[lid]
        if lens.get("values_by") != "state":
            bad.append(f"{lid}: values not written once per province (values_by)")
        values = cell_values(lens, owner)
        off = [c for c, o in enumerate(owner) if values[c] != (f(codes[o]) if o >= 0 else None)]
        if off:
            bad.append(f"{lid}: {len(off)} hexes whose value is not their unit's ({off[:5]})")
    if bad:
        return [("FAIL", f"names: {m}") for m in bad]
    return [("PASS", f"names: {years[0]}-{years[-1]} newborns, {len(b['errata'])} errata; {len(d['periods'])} periods "
                     f"by province, {len(pairs)} game pairs")]

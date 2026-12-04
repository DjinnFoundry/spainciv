"""«Escuela infantil, 0-2 años»: the share of children aged 0 to 2 enrolled in early childhood education, by autonomous
community (the Ministry of Education's net enrolment rates, sources/es/educabase_escolarizacion.py; DECISIONS
E568-E570, F234-F235).

One lens, `escuela_infantil` in the group "knowledge", right after «Estudios superiores». The Ministry publishes nothing
below the community, so each hex takes its community's 0-2 net rate of the latest school year as a share (hex →
province → community), written once per province (`values_by: "state"`); Ceuta and Melilla have their own rows.
Spain's figure is the TOTAL row (`national`, basis "source"). The colours run from 20 to 70 % (`DOMAIN`, our
convention, wide enough for every community's rate today; a value beyond it takes the end colour) and the lens is
neutral: a rate says how many children go, not whether they should. The value has one decimal, as published. The
tooltip has one line per community, in a file of its own that the map loads when the lens first opens (`places_from`,
FILE): its rates under one, at one and at two, and its 0-2 rate ten school years earlier (the 0-2 rate of the latest
year is the lens value above it, so the line does not repeat it).

The Ministry's older series carry 0.0 for years some communities did not report (Galicia's 0-2 rate is 0.0 until
2001-02, Navarra's until 1999-00): the interim keeps them as published, and `lens()` refuses a 0.0 in any year the
tooltip shows (F235).

The builder is spain.py, which calls `lens()`; SOURCES go into its REQUIRES. `check()` tests the lens against the
`escolarizacion` block it carries and, for the country's own map, against the interim.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import cell_values
from ..core.lang import Text, tr
from ..core.store import interim_dir, load_interim, web_dir as store_web_dir
from ..countries import active
from ..sources.es.educabase_escolarizacion import ID as SOURCE
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES
from . import lens_files
from .lenses import places_file
from .spain_daily import share_text
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .spain_wellbeing import cell_communities

SOURCES = [SOURCE]
FILE = "escuela_infantil"
LENS_ID = "escuela_infantil"
AFTER = "bachelors"  # the lens goes right after «Estudios superiores»
DOMAIN = [0.2, 0.7]  # 20 to 70 %: every community's rate today, with room either side (our convention, E568)
DIGITS = 3  # a share with three decimals: the published rate, one decimal of a percentage
YEARS_BACK = 10  # the tooltip's earlier school year
POPULATION_FROM = "2012-13"  # PX note 3: INE's intercensal population from this school year
NAVARRA_FROM = "2009-10"  # PX note 2: Navarra's change of criterion
# Slate teal to cream: not the ramp of any other lens.
RAMP = ["#132a33", "#1f4f5c", "#3a7f80", "#78aa8c", "#c3d49a", "#f8f0c4"]

NAME = tr("Escuela infantil, 0-2 años", "Nursery school, ages 0–2")
UNIT = tr("niños de 0 a 2 años en escuela infantil", "children aged 0–2 in nursery school")
AVANCE = tr("avance", "provisional")
NO_FIGURE = tr("sin dato", "no figure")
# The Ministry's note 1, word for word, and its English (ours).
SCOPE = tr("«se refiere al alumnado escolarizado en centros autorizados por las Administraciones Educativas»",
           "“it refers to pupils enrolled in centres authorised by the education administrations” (our translation)")


def years_before(year: str, n: int = YEARS_BACK) -> str:
    """'2025-26' → '2015-16': the school year n years earlier."""
    start = int(year[:4]) - n
    return f"{start}-{(start + 1) % 100:02d}"


def year_text(data: dict) -> Text:
    """'curso 2025-26 (avance)' / 'school year 2025-26 (provisional)'; without the parenthesis for a final year."""
    tail = tr(" ({a})", " ({a})").format(a=AVANCE) if data["avance"] else tr("", "")
    return tr("curso {y}{t}", "school year {y}{t}").format(y=data["latest"], t=tail)


def rate_text(rate: float | None) -> Text:
    """A published rate (63.9) as a percentage in each language ('63,9 %', '63.9%')."""
    return NO_FIGURE if rate is None else share_text(rate / 100, 1)


def share(rate: float | None) -> float | None:
    """A published rate (63.9) as the lens's share (0.639)."""
    return None if rate is None else round(rate / 100, DIGITS)


def line(code: str, data: dict) -> Text:
    """A community in the tooltip: its three ages and its 0-2 rate YEARS_BACK school years earlier (its latest 0-2 rate
    is the lens value)."""
    year, ages = data["latest"], data["ages"]
    rate = lambda age, y=year: ages[age]["communities"][code].get(y)
    before = years_before(year)
    return tr("{n} · menos de 1 año {lt1} · con 1 año {one} · con 2 años {two} · 0 a 2 años en {b}: {rb}",
              "{n} · under one {lt1} · aged one {one} · aged two {two} · aged 0–2 in {b}: {rb}").format(
        n=COMMUNITY_NAMES[code], lt1=rate_text(rate("lt1")), one=rate_text(rate("1")), two=rate_text(rate("2")),
        b=before, rb=rate_text(rate("0_2", before)))


def note() -> Text:
    return tr(
        "Una cifra por comunidad autónoma: el Ministerio no publica nada más fino. Cuenta solo los centros autorizados "
        "por la administración educativa: un niño en una guardería sin esa autorización o cuidado en casa cuenta como "
        "no escolarizado.",
        "One figure per autonomous community: the Ministry publishes nothing finer. It counts only centres authorised "
        "by the education administration: a child in an unauthorised nursery or cared for at home counts as not "
        "enrolled.")


def description(data: dict) -> Text:
    """What the rate is, what it leaves out, its population, the avance, Navarra's change, the colours and the tooltip,
    sentence by sentence (joined with a space)."""
    year, before = data["latest"], years_before(data["latest"])
    spain = rate_text(data["ages"]["0_2"]["nation"][year])
    parts = [tr(
        "Proporción de niños de 0 a 2 años escolarizados en Educación Infantil o Educación Especial, por comunidad "
        "autónoma, en el curso {y} (tasa neta de escolaridad de la Estadística de las Enseñanzas no universitarias, "
        "Ministerio de Educación, Formación Profesional y Deportes; España, {s}).",
        "Share of children aged 0 to 2 enrolled in early childhood education (Educación Infantil) or special "
        "education, by autonomous community, in the {y} school year (net enrolment rate of the Ministry of Education, Vocational "
        "Training and Sports' statistics of non-university education; Spain: {s}).").format(y=year, s=spain),
        tr("Es el alumnado de esas edades dividido por la población del INE de la misma edad, tal como lo publica el "
           "Ministerio; la cifra se usa sin cambios.",
           "It is the pupils of those ages divided by INE's population of the same age, as the Ministry publishes it; "
           "the figure is used unchanged."),
        tr("La nota del Ministerio dice que {q}: un niño en una guardería sin esa autorización o cuidado en casa cuenta "
           "como no escolarizado.",
           "The Ministry's note says {q}: a child in an unauthorised nursery or cared for at home counts as not "
           "enrolled.").format(q=SCOPE),
        tr("Desde el curso {p} la población es la serie intercensal del INE a 1 de enero (Estadística Continua de "
           "Población).",
           "From the {p} school year the population is INE's intercensal series on 1 January (Estadística Continua de "
           "Población).").format(p=POPULATION_FROM)]
    if data["avance"]:
        parts.append(tr("Las cifras del curso {y} son un avance y el Ministerio las revisará.",
                        "The figures of the {y} school year are provisional and the Ministry will revise them.").format(
            y=year))
    navarra = tr("Navarra cambió en el curso {n} el criterio con que cuenta los centros de 0 a 3 años que no dependen "
                 "de la administración educativa",
                 "Navarre changed in the {n} school year how it counts centres for children aged 0 to 3 that do not "
                 "depend on the education administration").format(n=NAVARRA_FROM)
    if before > NAVARRA_FROM:
        navarra += tr(", antes de los años que muestra la ficha.", ", before the years the tooltip shows.")
    else:
        navarra += tr("; su serie no compara bien a uno y otro lado de ese curso.",
                      "; its series does not compare across that year.")
    parts.append(navarra)
    parts.append(tr(
        "Los colores van del 20 al 70 %, una convención nuestra que abarca la tasa de todas las comunidades; una tasa "
        "fuera de ese tramo toma el color del extremo.",
        "Colours run from 20% to 70%, a convention of ours that covers every community's rate; a rate beyond that "
        "range takes the end colour."))
    parts.append(tr(
        "La ficha de cada comunidad da también la tasa de menos de 1 año, con 1 año y con 2 años, y la de 0 a 2 "
        "años del curso {b}.",
        "Each community's tooltip also gives the rate under one, at one and at two, and the 0–2 rate of the {b} school "
        "year.").format(b=before))
    return Text(**{lang: " ".join(p[lang] for p in parts) for lang in ("es", "en")})


def rates(data: dict) -> tuple[float, dict[str, float]]:
    """(Spain's 0-2 rate, each community's) of the latest year, as published."""
    a, year = data["ages"]["0_2"], data["latest"]
    return a["nation"][year], {c: a["communities"][c][year] for c in COMMUNITIES}


def shown_zeros(data: dict) -> list[str]:
    """The places and years whose rate the map or the tooltip shows and the Ministry gives as 0.0: in its older series
    a 0.0 marks a year a community did not report, not a year no child went (F235)."""
    year, before = data["latest"], years_before(data["latest"])
    shown = [(age, year) for age in ("0_2", "lt1", "1", "2")] + [("0_2", before)]
    return [f"{place} {y} ({age})" for age, y in shown
            for place, series in [("nation", data["ages"][age]["nation"]), *data["ages"][age]["communities"].items()]
            if series.get(y) == 0.0]


def lens(world: dict, data: dict | None = None) -> tuple[dict, dict]:
    """The lens and its places_from file. `data` is the interim of SOURCE (loaded when omitted). Fails when a rate it
    shows is a 0.0 (shown_zeros)."""
    data = load_interim(SOURCE) if data is None else data
    if zeros := shown_zeros(data):
        raise RuntimeError(f"{SOURCE}: 0.0 rates in the years the lens shows, a year not reported: {zeros}")
    spain, comms = rates(data)
    shares = {c: share(v) for c, v in comms.items()}
    codes = list(COMMUNITIES)
    index = {c: i for i, c in enumerate(codes)}
    of_cell = cell_communities(world)
    out = {
        "id": LENS_ID, "group": "knowledge", "name": NAME,
        "heading": tr("{n} · {y}", "{n} · {y}").format(n=NAME, y=year_text(data)),
        "icon": None, "emoji": "🧸", "format": "pct", "decimals": 1, "unit": UNIT, "scale": "linear", "higher_is": "neutral",
        "ramp": RAMP, "domain": DOMAIN, "source": SOURCE, "touch_details": True, "note": note(),
        "description": description(data), **national(share(spain), "source", DIGITS),
        "values": [shares[c] if c else None for c in of_cell], "values_by": "state",
        "places_from": FILE, "units": unit_figures("community", shares, DIGITS),
        # What check() needs, so it reads the map's own file.
        "escolarizacion": {"year": data["latest"], "avance": data["avance"], "nation": spain, "communities": comms},
    }
    names = [line(c, data) for c in codes]
    return out, places_file(names, [[index[c]] if c else None for c in of_cell])


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has the lens with its escolarizacion block and its places_from file; every hex carries its
    community's rate as a share; `national` is the TOTAL row; for the country's own map the block matches the interim.
    Nothing to check on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    lenses = lens_files.load(web, optional=True)
    if lenses is None:
        return [("NOTE", "nursery school lens: no lenses.json yet")]
    lens_ = next((l for l in lenses["lenses"] if l["id"] == LENS_ID), None)
    if lens_ is None or "escolarizacion" not in lens_:
        return [("FAIL", f"nursery school lens: lens {LENS_ID} or its escolarizacion block missing")]
    world = json.loads((web / "world.json").read_text())
    s, bad = lens_["escolarizacion"], []
    comms = s["communities"]
    if sorted(comms) != list(COMMUNITIES):
        bad.append(f"the block has communities {sorted(comms)}")
    of_cell = cell_communities(world)
    values = cell_values(lens_, world["owner"])
    off = [i for i, (v, c) in enumerate(zip(values, of_cell)) if v != (share(comms.get(c)) if c else None)]
    if len(values) != len(of_cell) or off:
        bad.append(f"{len(off)} hexes whose value is not their community's rate ({off[:5]})")
    if lens_.get("national") != share(s["nation"]) or lens_.get("national_basis") != "source":
        bad.append(f"national {lens_.get('national')} is not the TOTAL row's {s['nation']} %")
    own = web.resolve() == store_web_dir().resolve() and (interim_dir() / f"{SOURCE}.json").exists()
    if own:
        data = load_interim(SOURCE)
        spain, want = rates(data)
        if (s["year"], s["avance"], s["nation"], comms) != (data["latest"], data["avance"], spain, want):
            bad.append("the escolarizacion block differs from the interim")
    path = web / f"{lens_.get('places_from')}.json"
    if not path.exists():
        bad.append(f"no {lens_.get('places_from')}.json")
    elif len(json.loads(path.read_text())["names"]) != len(COMMUNITIES):
        bad.append(f"{path.name} has no line for each of the {len(COMMUNITIES)} communities")
    if bad:
        return [("FAIL", f"nursery school lens: {m}") for m in bad]
    return [("PASS", f"nursery school lens: {s['year']}{' (avance)' if s['avance'] else ''}, Spain {s['nation']} %, "
                     f"{len(comms)} communities")]

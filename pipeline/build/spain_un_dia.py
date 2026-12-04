"""«Un día en España» / "A day in Spain": what people are doing at each ten minutes of the day, by autonomous
community, from INE's time-use survey (sources/es/ine_eet.py; DECISIONS E556-E559, A256).

One lens, `un_dia` in the group "life", shows one activity at one slot for one day type: each hex takes its survey
unit's share (hex → province → community; Ceuta and Melilla are one unit, as the survey groups them), written once per
province (`values_by: "state"`). The lens of lenses.json is DEFAULT, eating at 14:30 on an average day; the extension
web/js/ext/unDia swaps the slot, activity and day type in the browser from `un_dia.json` (FILE), and adds the view
«La comida y el sol», the midday meal against the mean solar noon of each hex.

Colours: each activity has its own domain, 0 to its highest share in any unit, slot or day type (`domain`), the same
for every slot, so scrubbing the hours shows the country falling asleep and waking up and a small gap between
communities does not fill a whole ramp (our convention).

`un_dia.json` holds the shares and their 95 % margins in tenths of a point (0..1000), for each unit and slot whether
INE would vouch for the figure (`sample`: "z" no diary doing it, "l" fewer than 30, "." enough; ine_eet.MIN_OBS) and
for each community its verdict against the rest of Spain ("+", "-", "0"; ine_eet.compare). spain.py calls `lens()`;
`check()` tests the lens against the `un_dia` block it carries and the file against the interim, its size budget and
INE's newer waves.
"""

from __future__ import annotations

import gzip
import json
from datetime import date
from pathlib import Path

from ..check import cell_values
from ..core.lang import Num, Text, tr
from ..core.store import interim_dir, load_interim, web_dir as store_web_dir, write_web
from ..countries import active
from ..sources.es.ine_eet import (ACTIVITIES, DAY_TYPES, ID as SOURCE, MIN_OBS, NATION, SAMPLE_OK, SAME, WAVE, WAVES,
                                  sample_mark, slot_label)
from ..sources.es.provinces import COMMUNITY_NAMES, COMMUNITY_OF
from . import lens_files
from .spain_national import national

SOURCES = [SOURCE]
REQUIRES = SOURCES
FILE = "un_dia"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
LENS_ID = "un_dia"
GROUP = "life"
VERSION = 1
DEFAULT = {"slot": 51, "activity": "come", "day_type": "todos"}  # 14:30, eating, an average day
BUDGET = 120_000  # bytes of un_dia.json gzipped (the Spanish file; the English overlay holds only names)
# Night blue to morning cream: the hours of a day. Not the ramp of the sun lens or of any share lens.
RAMP = ["#14213d", "#28406b", "#3f6f8f", "#69a39b", "#b9cf9a", "#f4efd2"]
UNITS = [*WAVES[WAVE]["units"]]  # the survey's 18 units, in INE's order
UNIT_NAMES = {**{c: COMMUNITY_NAMES[c] for c in UNITS if c != "18"},
              "18": tr("Ceuta y Melilla", "Ceuta and Melilla")}
# A province → its survey unit (Ceuta 51 and Melilla 52 → 18).
UNIT_OF = {p: ("18" if c in ("18", "19") else c) for p, c in COMMUNITY_OF.items()}

# What each activity groups, as the panel's chips name them and as a sentence says what people are doing.
ACTIVITY_TEXT = {
    "duerme": (tr("Duerme", "Asleep"), tr("durmiendo", "asleep")),
    "come": (tr("Come", "Eating"), tr("comiendo", "eating")),
    "trabaja": (tr("Trabaja", "Working"), tr("trabajando", "working")),
    "tele": (tr("Ve la tele", "Watching TV"), tr("viendo la tele", "watching TV")),
}
DAY_TEXT = {"todos": tr("todos los días", "all days"), "lunes-jueves": tr("de lunes a jueves", "Monday to Thursday"),
            "viernes-domingo": tr("de viernes a domingo", "Friday to Sunday")}
NAME = tr("Un día en España", "A day in Spain")


def unit_of_cell(world: dict) -> list[str | None]:
    """The survey unit of each hex (owner → province → unit), None off Spanish land."""
    provs = [s["fips"] if isinstance(s, dict) else s for s in world["states"]]
    return [UNIT_OF[provs[o]] if o >= 0 else None for o in world["owner"]]


def domain(data: dict, activity: str) -> list[float]:
    """[0, the activity's highest share in any unit, slot and day type], as a share (0..1)."""
    top = max(max(u["share"][dt][activity]) for u in data["units"].values() for dt in DAY_TYPES)
    return [0, top / 1000]


def clock(slot: int) -> str:
    """The slot's start as the map writes it: "14:30", midnight "00:00"."""
    return slot_label(slot).replace("24:00", "00:00")


def heading(activity: str, slot: int, day_type: str) -> Text:
    return tr("{doing} a las {time} · {days}", "{doing} at {time} · {days}").format(
        doing=ACTIVITY_TEXT[activity][1].map(lambda s, _: s[:1].upper() + s[1:]), time=clock(slot),
        days=DAY_TEXT[day_type])


NOTE = tr(
    "Encuesta de 2009-2010, márgenes al 95 %: entre dos comunidades vecinas, diferencias de unos pocos puntos son ruido. "
    "Hora del reloj de cada sitio: en Canarias, una hora menos que en la península.",
    "A 2009-2010 survey, margins at 95%: between two neighbouring communities, gaps of a few points are noise. Each "
    "place's own clock time: in the Canaries, an hour behind the mainland.")


def description(data: dict) -> Text:
    d, v = data["design_effect"], DEFAULT
    margins = [data["units"][u]["margin"][v["day_type"]][v["activity"]][v["slot"]] for u in UNITS]
    return tr(
        "Proporción de personas de 10 años o más que a esa hora tienen como actividad principal dormir, comer, su "
        "trabajo remunerado o ver la televisión, según los diarios de la Encuesta de Empleo del Tiempo {wave} del INE "
        "({n} personas, cada una un día en franjas de diez minutos). El INE publica estos ritmos solo para toda "
        "España; los de cada comunidad los calculamos con los microdatos y el mismo estimador, que reproduce todas las "
        "celdas de sus tablas 3.1 y 7.1a. Cada hexágono lleva la cifra de su comunidad, y Ceuta y Melilla comparten "
        "una, como en la encuesta. La encuesta se diseñó para dar cifras fiables por comunidad de lo que se hace a lo "
        "largo del día, no franja a franja: a las {time}, el margen al 95 % de los que están {doing} va de {lo} a {hi} "
        "puntos según la comunidad (errores con los hogares como conglomerados, por la raíz del efecto de diseño "
        "{deff} que dan los errores del propio INE, tabla 08005), y donde menos de {min_obs} diarios hacen la actividad, el "
        "INE no da la cifra por fiable. Los colores de cada actividad van de 0 a su máximo en cualquier comunidad, "
        "hora y tipo de día, una convención nuestra. La hora es la del reloj de cada casa: en Canarias, una hora menos.",
        "Share of people aged 10 and over whose main activity at that time is sleeping, eating, their paid work or "
        "watching television, from the diaries of INE's {wave} Time Use Survey ({n} people, each one day in "
        "ten-minute slots). INE publishes these rhythms for Spain only; those of each community are ours, from the "
        "microdata with the same estimator, which reproduces every cell of its tables 3.1 and 7.1a. Each hex carries "
        "its community's figure, and Ceuta and Melilla share one, as in the survey. The survey was designed to give "
        "reliable community figures for what is done over the day, not slot by slot: at {time}, the 95% margin of "
        "those {doing} runs from {lo} to {hi} points depending on the community (errors with households as "
        "clusters, times the square root of the design effect {deff} that INE's own errors give, table 08005), and "
        "where fewer than {min_obs} diaries show the activity, INE does not vouch for the figure. Each activity's colours "
        "run from 0 to its highest in any community, time and day type, a convention of ours. The time is each "
        "home's clock: an hour behind in the Canaries.").format(
        wave=data["wave"], n=Num(data["units"][NATION]["diaries"], 0), time=clock(v["slot"]),
        doing=ACTIVITY_TEXT[v["activity"]][1], deff=Num(d["deff"], 2), lo=Num(min(margins) / 10, 1),
        hi=Num(max(margins) / 10, 1), min_obs=MIN_OBS)


def figure(data: dict, unit: str, view: dict = DEFAULT) -> float:
    return data["units"][unit]["share"][view["day_type"]][view["activity"]][view["slot"]] / 1000


def lens(world: dict, data: dict | None = None) -> dict:
    """The lens of lenses.json, on DEFAULT."""
    data = load_interim(SOURCE) if data is None else data
    values = {u: figure(data, u) for u in UNITS}
    act, slot, dt = DEFAULT["activity"], DEFAULT["slot"], DEFAULT["day_type"]
    return {
        "id": LENS_ID, "group": GROUP, "name": NAME, "heading": heading(act, slot, dt), "icon": "l-clock",
        "emoji": "🕰️", "format": "pct", "decimals": 0, "unit": tr("de 10 años o más", "aged 10 and over"),
        "scale": "linear", "higher_is": "neutral", "ramp": RAMP, "domain": domain(data, act), "source": SOURCE,
        "touch_details": True, "note": NOTE, "description": description(data),
        **national(figure(data, NATION), "source", 3),
        "values": [values[u] if u else None for u in unit_of_cell(world)], "values_by": "state",
        # What check() needs, so it reads the map's own file.
        "un_dia": {"wave": data["wave"], "unread_microdata": data["unread_microdata"],
                   "announced": data.get("announced"), **DEFAULT, "units": values},
    }


def doc(data: dict) -> dict:
    """un_dia.json (docs/DATA_CONTRACTS.md)."""
    acts = {a["id"]: a["codes"] for a in data["activities"]}
    units = {}
    for u in [*UNITS, NATION]:
        x = data["units"][u]
        units[u] = {"name": UNIT_NAMES.get(u, tr("España", "Spain")), "diaries": x["diaries"],
                    "households": x["households"], "share": x["share"], "margin": x["margin"],
                    "sample": x["sample"], **({"verdict": x["verdict"]} if "verdict" in x else {})}
    return {
        "version": VERSION, "wave": data["wave"], "unread_microdata": data["unread_microdata"],
        "announced": data.get("announced"), "vintage": tr(f"Encuesta de Empleo del Tiempo {data['wave']} (INE)",
                                                          f"Time Use Survey {data['wave']} (INE)"),
        "sources": [SOURCE], "first": data["first"], "step": data["step"], "slots": data["slots"],
        "activities": [{"id": a, "codes": acts[a], "label": ACTIVITY_TEXT[a][0], "doing": ACTIVITY_TEXT[a][1],
                        "domain": domain(data, a)} for a in ACTIVITIES],
        "day_types": list(DAY_TYPES), "default": DEFAULT,
        "units": units, "community_of": dict(sorted(UNIT_OF.items())),
        "lunch": data["lunch"], "meal_window": data["meal_window"], "seasons": data["seasons"],
        "design_effect": data["design_effect"], "validation": data["validation"],
    }


def build():
    write_web(f"{FILE}.json", doc(load_interim(SOURCE)))


def gz_size(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def newer(wave: str | None, than: str) -> bool:
    return bool(wave) and wave[:4] > than[:4]


def check(web_dir, today: date | None = None) -> list[tuple[str, str]]:
    """Spain's map has the lens with its un_dia block, every hex carrying its unit's figure for DEFAULT; un_dia.json has
    every unit, day type and activity with 144 slots of shares within 0..1000 and their sample marks, no verdict other
    than "0" on a share of 0 or 100 % or on a mark short of enough diaries, Ceuta and Melilla mapped to one unit, fits
    BUDGET gzipped, and for the country's own map matches the interim. A WARN when INE's page links microdata no wave
    reads or the announced release date of a newer wave has passed, a NOTE while it is still to come. Nothing to check
    on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    lenses = lens_files.load(web, optional=True)
    if lenses is None:
        return [("NOTE", "day lens: no lenses.json yet")]
    lens_ = next((l for l in lenses["lenses"] if l["id"] == LENS_ID), None)
    if lens_ is None or "un_dia" not in lens_:
        return [("FAIL", f"day lens: lens {LENS_ID} or its un_dia block missing")]
    world = json.loads((web / "world.json").read_text())
    block, bad, out = lens_["un_dia"], [], []
    values = block["units"]
    if sorted(values) != sorted(UNITS):
        bad.append(f"the block has units {sorted(values)}")
    of_cell = unit_of_cell(world)
    cells = cell_values(lens_, world["owner"])
    off = [i for i, (v, u) in enumerate(zip(cells, of_cell)) if v != (values.get(u) if u else None)]
    if len(cells) != len(of_cell) or off:
        bad.append(f"{len(off)} hexes whose value is not their unit's figure ({off[:5]})")
    path = web / f"{FILE}.json"
    d = json.loads(path.read_text()) if path.exists() else None
    if d is None:
        bad.append(f"no {FILE}.json")
    else:
        if d.get("community_of", {}).get("51") != "18" or d["community_of"].get("52") != "18":
            bad.append("Ceuta and Melilla are not mapped to unit 18")
        for u in [*UNITS, NATION]:
            x = d.get("units", {}).get(u)
            if x is None:
                bad.append(f"{FILE}.json: no unit {u}")
                continue
            marks = {sample_mark(0), sample_mark(1), SAMPLE_OK}
            for dt in DAY_TYPES:
                for a in ACTIVITIES:
                    s = x["share"].get(dt, {}).get(a)
                    if not s or len(s) != 144 or not all(0 <= v <= 1000 for v in s):
                        bad.append(f"{FILE}.json: {u} {dt} {a} is not 144 shares within 0..1000")
                        continue
                    n = x.get("sample", {}).get(dt, {}).get(a, "")
                    if len(n) != 144 or not set(n) <= marks:
                        bad.append(f"{FILE}.json: {u} {dt} {a} has no 144 sample marks")
                        continue
                    shaky = [k for k, v in enumerate(x.get("verdict", {}).get(dt, {}).get(a, ""))
                             if v != SAME and (s[k] in (0, 1000) or n[k] != SAMPLE_OK)]
                    if shaky:
                        bad.append(f"{FILE}.json: {u} {dt} {a} has verdicts on too few diaries at slots {shaky[:5]}")
            if u != NATION and len(x.get("verdict", {}).get("todos", {}).get("come", "")) != 144:
                bad.append(f"{FILE}.json: {u} has no verdicts")
        complete = all(u in d.get("units", {}) for u in [*UNITS, NATION])
        for k in range(144) if complete else ():
            for dt in DAY_TYPES:
                if sum(d["units"][NATION]["share"][dt][a][k] for a in ACTIVITIES) > 1000:
                    bad.append(f"{FILE}.json: Spain's four shares at slot {k} {dt} add up to over 100 %")
                    break
        size = gz_size(path)
        if size > BUDGET:
            bad.append(f"{FILE}.json is {size / 1e3:.0f} kB gzipped, over the {BUDGET / 1e3:.0f} kB budget")
        if complete and {u: figure(d, u) for u in UNITS} != values:
            bad.append(f"the lens's figures differ from {FILE}.json's")
    own = web.resolve() == store_web_dir().resolve() and (interim_dir() / f"{SOURCE}.json").exists()
    if own and d is not None and not bad:
        data = load_interim(SOURCE)
        if any(d["units"][u]["share"] != data["units"][u]["share"] for u in d["units"]) or d["lunch"] != data["lunch"]:
            bad.append(f"{FILE}.json differs from the interim")
    unread = block.get("unread_microdata") or []
    if unread:
        out.append(("WARN", f"day lens: INE's page links microdata no wave of ine_eet.WAVES reads ({', '.join(unread)}): "
                            f"a newer wave? The map shows {block['wave']}"))
    announced = block.get("announced")
    if announced and newer(announced["wave"], block["wave"]):
        when = date.fromisoformat(announced["date"])
        if when <= (today or date.today()):
            out.append(("WARN", f"day lens: INE announced the {announced['wave']} wave for {announced['date']}, a date "
                                f"now passed; the map still shows {block['wave']} (ine_eet.WAVES)"))
        elif not unread:
            out.append(("NOTE", f"day lens: INE's calendar announces the {announced['wave']} wave for "
                                f"{announced['date']}; the map shows {block['wave']}"))
    if bad:
        return out + [("FAIL", f"day lens: {m}") for m in bad]
    return out + [("PASS", f"day lens: {block['wave']}, {len(values)} units, {FILE}.json "
                           f"{gz_size(path) / 1e3:.0f} kB gzipped")]

"""Spain's waiting-list lenses, from the ministry's SISLE-SNS (sources/es/sisle.py; DECISIONS E290-E295).

Two lenses in the group "life", after the coverage lenses: the mean days already waited by the patients on the
surgical waiting list (`surgery_wait`) and on the list for a first specialist consultation (`specialist_wait`) on the
latest cut. SISLE publishes nothing below the autonomous community, so a hex takes its community's figure (hex →
province → community) and the map follows community borders; Ceuta and Melilla have their own rows. Spain's figure is
the SNS row (`national`, basis "source").

The colour scale is fixed at 0-180 days, the six months the report uses as its surgical threshold; the specialist
lens keeps it so the two maps compare. The tooltip has one line per community: its patients, its rate per 1,000 as
published (tarjeta sanitaria population, F121), its share over six months or 60 days (consultations: the latest cut
only, the definition changed between editions, E291), its longest specialty among those with at least MIN_PATIENTS
patients (our convention, E292) and its December series. The lines go in a file of their own that the map loads when
the lens first opens (`places_from`), to keep lenses.json within its budget (spain_hacienda.LENSES_GZIP_BUDGET).

The builder is spain.py, which calls `lenses()`; SOURCES go into its REQUIRES. `check()` tests the lenses against the
`sisle` block each carries and, for the country's own map, against the interim.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ..core.lang import Num, Text, tr
from ..core.store import interim_dir, load_interim, web_dir as store_web_dir
from ..countries import active
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES
from ..sources.es.sisle import CONSULT, SURGERY
from .lenses import places_file
from .spain_daily import share_text
from .spain_lens_units import units as unit_figures
from .spain_national import national
from .spain_transit import RAMP
from .spain_wellbeing import cell_communities
from .texts_es import date_text

SOURCES = ["sisle_listas_espera"]
SOURCE = SOURCES[0]
LENS_IDS = ("surgery_wait", "specialist_wait")
LIST_OF = {"surgery_wait": SURGERY, "specialist_wait": CONSULT}
# Their tooltip lines ({names, labels}, places_from), loaded when the lens first opens.
FILES = {"surgery_wait": "listas_espera_cirugia", "specialist_wait": "listas_espera_consultas"}
DOMAIN = [0, 180]  # days: six months, the report's own threshold for surgery
MIN_PATIENTS = 100  # the longest specialty is chosen among those with at least this many patients (our convention)

# The ministry's specialty labels (tools/sisle_pdf.SPECIALTIES) as each language writes them.
SPECIALTIES = {
    "Cirugía General y de Digestivo": tr("Cirugía general y digestiva", "General and digestive surgery"),
    "Ginecología": tr("Ginecología", "Gynaecology"), "Oftalmología": tr("Oftalmología", "Ophthalmology"),
    "ORL": tr("Otorrinolaringología", "Ear, nose and throat"),
    "Traumatología": tr("Traumatología", "Trauma and orthopaedics"), "Urología": tr("Urología", "Urology"),
    "Cirugía Cardiaca": tr("Cirugía cardiaca", "Cardiac surgery"),
    "Angiología/Cir. Vascular": tr("Angiología y cirugía vascular", "Vascular surgery"),
    "Cirugía Maxilofacial": tr("Cirugía maxilofacial", "Maxillofacial surgery"),
    "Cirugía Pediátrica": tr("Cirugía pediátrica", "Paediatric surgery"),
    "Cirugía Plástica": tr("Cirugía plástica", "Plastic surgery"),
    "Cirugía Torácica": tr("Cirugía torácica", "Thoracic surgery"), "Neurocirugía": tr("Neurocirugía", "Neurosurgery"),
    "Dermatología": tr("Dermatología", "Dermatology"), "Neurología": tr("Neurología", "Neurology"),
    "C.Gral y A.Digestivo": tr("Cirugía general y digestiva", "General and digestive surgery"),
    "Digestivo": tr("Aparato digestivo", "Gastroenterology"), "Cardiología": tr("Cardiología", "Cardiology"),
}

LENSES = {
    "surgery_wait": {
        "name": tr("Espera quirúrgica", "Surgery wait"), "icon": "l-surgery-wait", "emoji": "⏳",
        "what": tr("una operación programada", "planned surgery"),
        "share": tr("{s} más de 6 meses", "{s} over 6 months"),
        "until": tr("la operación", "the operation"),
    },
    "specialist_wait": {
        "name": tr("Espera para el especialista", "Specialist wait"), "icon": "l-specialist-wait", "emoji": "🩺",
        "what": tr("una primera consulta con el especialista", "a first specialist consultation"),
        "share": tr("{s} más de 60 días", "{s} over 60 days"),
        "until": tr("la consulta", "the consultation"),
    },
}
UNIT, UNIT_ONE = tr("días", "days"), tr("día", "day")
DAYS = tr("{d} días", "{d} days")
NO_FIGURE = tr("sin dato", "n/a")
QUOTE = tr("«cada administración es responsable de la veracidad de los datos y de aplicar criterios de cómputo»",
           "“each administration is responsible for the accuracy of the data and for applying the counting "
           "criteria” (our translation)")


def cut_text(iso: str) -> Text:
    return date_text(date.fromisoformat(iso))


def days_text(d) -> Text:
    return NO_FIGURE if d is None else (tr("1 día", "1 day") if d == 1 else DAYS.format(d=d))


def longest(specialties: list[dict]) -> dict | None:
    """The specialty with the longest mean wait among those with at least MIN_PATIENTS patients (ties by label)."""
    shown = [s for s in specialties if s["days"] is not None and (s["patients"] or 0) >= MIN_PATIENTS]
    return min(shown, key=lambda s: (-s["days"], s["name"]), default=None)


def line(key: str, code: str, c: dict, latest: str) -> Text:
    """A community in the tooltip: its mean days, rate, share (latest cut), patients, longest specialty and series."""
    meta, now = LENSES[key], c["latest"]
    parts = [tr("{n}: {d} de media", "{n}: {d} on average").format(n=COMMUNITY_NAMES[code], d=days_text(now["days"]))]
    if now.get("rate") is not None:
        parts.append(tr("{r} en lista por 1.000 personas con tarjeta sanitaria",
                        "{r} listed per 1,000 people with a health card").format(r=Num(now["rate"], 2)))
    if now.get("share") is not None:
        parts.append(meta["share"].format(s=share_text(now["share"], 1)))
    if now.get("patients") is not None:
        parts.append(tr("{p} pacientes", "{p} patients").format(p=Num(now["patients"])))
    if top := longest(now.get("specialties", [])):
        parts.append(tr("más espera: {s}, {d}", "longest: {s}, {d}").format(s=SPECIALTIES[top["name"]],
                                                                            d=days_text(top["days"])))
    cuts = sorted(c["series"])
    if len(cuts) > 1:
        values = [c["series"][k]["days"] for k in cuts]
        series = Text(**{lang: " · ".join(NO_FIGURE[lang] if v is None else str(v) for v in values)
                         for lang in ("es", "en")})
        word = tr("diciembre", "December") if all(k[5:] == "12-31" for k in cuts) else tr("cortes", "cuts")
        parts.append(tr("{w} {a}–{b}: {s} días", "{w} {a}–{b}: {s} days").format(
            w=word, a=cuts[0][:4], b=cuts[-1][:4], s=series))
    return Text(**{lang: " · ".join(p[lang] for p in parts) for lang in ("es", "en")})


def note(key: str, latest: str) -> Text:
    return tr(
        "Cifras por comunidad autónoma: SISLE no publica nada más fino. Son los días que ya llevaban esperando quienes "
        "seguían en lista el {date}, no el tiempo desde que se entra en lista hasta {until}. Cada comunidad envía sus "
        "datos; el Ministerio los agrega y advierte que {quote}.",
        "Figures by autonomous community: SISLE publishes nothing finer. They are the days already waited by the people "
        "still on the list on {date}, not the time from being listed to {until}. Each community sends its own figures; "
        "the Ministry aggregates them and warns that {quote}.").format(
        date=cut_text(latest), until=LENSES[key]["until"], quote=QUOTE)


def description(key: str, data: dict, nation: dict) -> Text:
    """What the figure is, how the ministry computes it, our conventions and the scale, sentence by sentence (joined
    with a space); the rectification only on the list it touched (sisle.RECTIFIED["list"])."""
    latest, lst = data["latest"], LIST_OF[key]
    meta = LENSES[key]
    parts = [tr(
        "Media de días que llevaban esperando {what} los pacientes de la lista de espera estructural del Sistema "
        "Nacional de Salud el {date}, por comunidad autónoma (SISLE-SNS, Ministerio de Sanidad, RD 605/2003; España, "
        "{spain}). Estructural: pacientes que pueden ser atendidos y cuya espera «es atribuible a la organización y "
        "recursos disponibles». El Ministerio calcula la media como «la diferencia en días naturales entre la fecha de "
        "corte y la fecha de entrada»: es la espera acumulada hasta ese día, no lo que se tardará en llegar a {until}. "
        "La tasa por 1.000 es la del Ministerio, sobre la población con tarjeta sanitaria, tal como la publica. Cada "
        "comunidad aplica sus criterios de cómputo y el Ministerio no anota cuándo los cambia una comunidad: un salto "
        "en la serie de una comunidad puede venir de cómo cuenta, y las cifras no permiten saberlo. La especialidad "
        "con más espera se elige entre las que tienen al menos {min} pacientes, una convención nuestra. La serie son "
        "los cortes de diciembre, cada uno leído de su propio informe tal como se publica hoy; los informes avisan de "
        "que «se han subsanado en la serie algunos datos incorrectos de años previos», sin decir cuáles.",
        "Mean days that patients on the structural waiting list of the National Health System had been waiting for "
        "{what} on {date}, by autonomous community (SISLE-SNS, Ministry of Health, RD 605/2003; Spain: {spain}). "
        "Structural: patients who can be seen and whose wait “is due to the organisation and resources available”. The "
        "Ministry computes the mean as “the difference in calendar days between the cut date and the date of entry”: "
        "it is the wait so far, not how long it will take to reach {until}. The rate per 1,000 is the Ministry's, over "
        "the population holding a health card (tarjeta sanitaria), as published. Each community applies its own "
        "counting criteria and the Ministry does not note when a community changes them: a jump in one community's "
        "series may come from how it counts, and the figures cannot tell. The longest specialty is chosen among those "
        "with at least {min} patients, our convention. The series are the December cuts, each read from its own "
        "report as published today; the reports warn that “some incorrect figures of previous years have been "
        "corrected in the series” (our translation), without saying which.").format(
        what=meta["what"], date=cut_text(latest), spain=days_text(nation["days"]), until=meta["until"],
        min=MIN_PATIENTS)]
    if lst == SURGERY:
        parts.append(tr("La proporción de más de seis meses es la del último corte.",
                        "The share over six months is the latest cut's."))
    else:
        parts.append(tr(
            "Las diez especialidades del informe no son todas: suman menos que el total. La proporción de más de 60 "
            "días solo se da para el último corte, porque su definición cambió: hasta diciembre de 2023 contaba solo a "
            "los pacientes con cita asignada; desde diciembre de 2024 incluye también a los que, sin cita, llevaban más "
            "de 60 días en el registro.",
            "The report's ten specialties are not all of them: they add up to less than the total. The share over 60 "
            "days is given for the latest cut only, because its definition changed: up to December 2023 it counted "
            "only patients with an appointment date; since December 2024 it also includes those without one who had "
            "been on the register over 60 days."))
    if (rect := data.get("rectified")) and rect.get("list") == lst:
        parts.append(tr(
            "El informe del {cut} se rectificó el {when} por los datos de la lista quirúrgica de {who}; se usa la "
            "edición rectificada.",
            "The report of {cut} was rectified on {when} for {who}'s surgical-list data; the rectified edition is "
            "used.").format(cut=cut_text(latest), when=cut_text(rect["date"]), who=COMMUNITY_NAMES[rect["community"]]))
    parts.append(tr(
        "Los colores van de 0 a 180 días, los seis meses que el informe usa de umbral para la cirugía; más allá, el "
        "color del final.",
        "Colours run from 0 to 180 days, the six months the report uses as its surgical threshold; beyond, the end "
        "colour.") if lst == SURGERY else tr(
        "Los colores van de 0 a 180 días, la escala de la espera quirúrgica (seis meses, el umbral del informe para "
        "la cirugía; para las consultas usa 60 días), para que los dos mapas se comparen; más allá, el color del "
        "final.",
        "Colours run from 0 to 180 days, the scale of the surgery wait (six months, the report's surgical threshold; "
        "for consultations it uses 60 days), so the two maps compare; beyond, the end colour."))
    parts.append(tr("La lente Hospital mide lo lejos que queda el hospital; esta, cuánto se espera una vez en lista.",
                    "The Hospital lens measures how far the hospital is; this one, how long the wait is once listed."))
    return Text(**{lang: " ".join(p[lang] for p in parts) for lang in ("es", "en")})


def lens(key: str, data: dict, world: dict) -> tuple[dict, dict]:
    """A lens and its places_from file."""
    lst = data["lists"][LIST_OF[key]]
    latest = data["latest"]
    comms, nation = lst["communities"], lst["nation"][latest]
    codes = list(COMMUNITIES)
    index = {c: i for i, c in enumerate(codes)}
    of_cell = cell_communities(world)
    meta = LENSES[key]
    days = {c: comms[c]["latest"]["days"] for c in codes}
    out = {
        "id": key, "group": "life", "name": meta["name"],
        "heading": tr("{n} · {d}", "{n} · {d}").format(n=meta["name"], d=cut_text(latest)),
        "icon": meta["icon"], "emoji": meta["emoji"], "format": "int", "unit": UNIT, "unit_one": UNIT_ONE,
        "scale": "linear", "higher_is": "bad", "ramp": RAMP, "domain": DOMAIN, "source": SOURCE,
        "touch_details": True, "note": note(key, latest), "description": description(key, data, nation),
        **national(nation["days"], "source", 0),
        "values": [days[c] if c else None for c in of_cell],
        "places_from": FILES[key], "units": unit_figures("community", days, 0),
        # What check() needs, so it reads the map's own file.
        "sisle": {"cut": latest, "latest_published": data["latest_published"], "nation": nation["days"],
                  "communities": days},
    }
    names = [line(key, c, comms[c], latest) for c in codes]
    return out, places_file(names, [[index[c]] if c else None for c in of_cell])


def lenses(world: dict, data: dict | None = None) -> tuple[list[dict], dict[str, dict]]:
    """The two lenses, surgery first, and their places_from files by name (FILES). `data` is the interim of SOURCE
    (loaded when omitted)."""
    data = load_interim(SOURCE) if data is None else data
    out, files = [], {}
    for key in LENS_IDS:
        made, doc = lens(key, data, world)
        out.append(made)
        files[FILES[key]] = doc
    return out, files


def check(web_dir) -> list[tuple[str, str]]:
    """Spain's map has both lenses with their sisle block and places_from file; every hex carries its community's days;
    `national` is the SNS row (and, for the country's own map, both match the interim). A NOTE when the landing page
    links a newer cut than the map shows. Nothing to check on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    if not (web / "lenses.json").exists():
        return [("NOTE", "waiting-list lenses: no lenses.json yet")]
    by_id = {l["id"]: l for l in json.loads((web / "lenses.json").read_text())["lenses"]}
    of_cell = cell_communities(json.loads((web / "world.json").read_text()))
    own = web.resolve() == store_web_dir().resolve() and (interim_dir() / f"{SOURCE}.json").exists()
    data = load_interim(SOURCE) if own else None
    out, bad = [], []
    for key in LENS_IDS:
        lens_ = by_id.get(key)
        if lens_ is None or "sisle" not in lens_:
            bad.append(f"lens {key} or its sisle block missing")
            continue
        s = lens_["sisle"]
        comms = s["communities"]
        if data is not None:
            lst = data["lists"][LIST_OF[key]]
            want = {c: v["latest"]["days"] for c, v in lst["communities"].items()}
            if comms != want or s["nation"] != lst["nation"][data["latest"]]["days"]:
                bad.append(f"{key}: sisle block differs from the interim")
        if len(lens_["values"]) != len(of_cell):
            bad.append(f"{key}: {len(lens_['values'])} values for {len(of_cell)} hexes")
            continue
        off = [i for i, (v, c) in enumerate(zip(lens_["values"], of_cell)) if v != (comms[c] if c else None)]
        if off:
            bad.append(f"{key}: {len(off)} hexes whose value is not their community's days ({off[:5]})")
        if lens_.get("national") != s["nation"] or lens_.get("national_basis") != "source":
            bad.append(f"{key}: national {lens_.get('national')} is not the SNS row's {s['nation']}")
        if not (web / f"{lens_.get('places_from')}.json").exists():
            bad.append(f"{key}: no {lens_.get('places_from')}.json")
        if s["latest_published"] > s["cut"]:
            out.append(("NOTE", f"{key}: the ministry links a cut of {s['latest_published']}; the map shows "
                                f"{s['cut']} (sisle.REPORTS, then tools/sisle_pdf.py)"))
    if bad:
        return out + [("FAIL", f"waiting-list lenses: {m}") for m in bad]
    return out + [("PASS", "waiting-list lenses: " + ", ".join(
        f"{k} {by_id[k]['sisle']['cut']} Spain {by_id[k]['national']} days" for k in LENS_IDS))]

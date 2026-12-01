"""Spain's service coverage lenses (group "life", DECISIONS E235, E236, E168): minutes by car from each municipality's
capital to the nearest public general hospital (`hospital`) and to the nearest urgent care, an out-of-hours point or
one of those hospitals (`urgent_care`), over the IGN road network as the CartoCiudad router estimates it, without
traffic.

* **Destinations and pairs** come from sources/es/health_places.py, run again here on the cached geocoder answers, so
  the builder asks the same pairs the fetch routed. A pair the cache lacks fails the build ("refetch
  cartociudad_salud") instead of mixing old and new placements.
* **A municipality** takes its fastest route among its K nearest destinations (health_places.best_route); urgent care
  is the smaller of its hospital time and its time to the K_URGENT nearest urgent care points, so it is never more
  than the hospital's. Times are whole minutes; null where no road reaches a destination (an island without one).
* **A hex** takes the population-weighted mean of its municipalities (the `weights` of every municipal lens) and is
  labelled with the destination that most of its residents have nearest.
* **Shares** beyond each lens's two thresholds (map conventions: 30 and 60 min, 15 and 30 min) count municipalities,
  not hexes: Padrón residents of the municipalities over the threshold ÷ residents of those with a time.

The builder is spain.py, which calls `lenses()`; SOURCES go into its REQUIRES. `check()` tests the lenses in
lenses.json and, where the interims are at hand, the routes and the destinations they come from.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..core.geo import lonlat_scale, ring_area
from ..core.lang import Num, Text, tr
from ..core.store import interim_dir, load_interim, web_dir as store_web_dir
from ..sources.es import health_places as hp
from ..sources.es.names import title_es
from ..sources.es import osrm_contraste as osrm
from ..sources.es.sanidad import CNH_YEAR, stale
from .lenses import places_file
from .spain_daily import SPREAD, share_text
from .spain_longevity import held_units
from .spain_transit import RAMP

SOURCES = ["cnh_hospitales", "sanidad_urgencias", "osm_hospitales", "cartociudad_salud", "osrm_contraste", "siane"]
LENS_IDS = ("hospital", "urgent_care")
# Their tooltip lines, the destination each hex names ({names, labels}, places_from), loaded when the lens first opens
# so that lenses.json stays within its budget (spain_hacienda.LENSES_GZIP_BUDGET).
FILES = {"hospital": "hospital_destinos", "urgent_care": "urgencias_destinos"}
CUTS = {"hospital": (30, 60), "urgent_care": (15, 30)}  # minutes: conventions of the map
# Colour scales fixed at round values (map conventions too): the legend's ticks fall on 0, 30 min, 1 h, 1,5 h, 2 h and
# on 0, 5, 10, 15, 20 min, and the urgent care map is not stretched over the few far municipalities.
DOMAINS = {"hospital": [0, 120], "urgent_care": [0, 20]}
MAX_MIN = 300  # check: no municipality of Spain is five hours from a hospital by road
FASTEST_KMH = 130  # check: no route beats the straight line at the motorway limit
SNAP_S = 60  # check: and at FASTEST_KMH less this many seconds
KTH_WARN = 0.05  # check: WARN when more municipalities than this find their best at the K-th candidate
ALL_DAY = " · 24 h"
ABBREVIATIONS = {"dra", "sra", "srta", "ntra", "hnas", "avda", "sto", "sta", "gral", "hosp", "univ", "fdez"}


class MissingRoutes(RuntimeError):
    pass


def routes_index(rows: list[list]) -> dict[tuple, tuple | None]:
    """{pair key: (metres, seconds), or None when the router found no road or the route stopped short} from the
    interim's rows."""
    return {(k := hp.pair(r[:2], r[2:4])): hp.route_value(k, r[4], r[5]) for r in rows}


def municipal_best(munis: hp.Municipalities, places: list[tuple], routes: dict, k: int,
                   geocoded: dict, codes: list[str] | None = None) -> dict[str, hp.Best]:
    """{code: health_places.Best} for every municipality (or those of `codes`); raises MissingRoutes when the cache
    lacks a pair or a toponym the rules need."""
    out, missing = {}, 0
    for code in munis.codes if codes is None else codes:
        best = hp.route_from(code, munis, places, routes, k, geocoded)
        missing += len(best.missing) + bool(best.geocode)
        out[code] = best
    if missing:
        raise MissingRoutes(f"{missing} routes or toponyms are not in the cartociudad_salud cache (the destinations "
                            "changed?): refetch cartociudad_salud, then process it")
    return out


def minutes(seconds: float) -> int:
    return round(seconds / 60)


def best_minutes(best: dict[str, hp.Best]) -> dict[str, int | None]:
    """{code: whole minutes of its best route, None without one}."""
    return {c: minutes(b.route[0]) if b.route else None for c, b in best.items()}


def municipal_minutes(munis: hp.Municipalities, d: "Destinations", codes: list[str] | None = None
                      ) -> dict[str, int | None]:
    """Minutes by car from each municipality's capital (or those of `codes`) to its nearest public general hospital,
    as the Hospital lens counts them (the ¿Dónde te mudarías? panel takes them for its areas)."""
    h_sites, _ = hp.sites(d.hospitals)
    return best_minutes(municipal_best(munis, h_sites, d.routes, hp.K_HOSPITAL, d.geocoded, codes))


def tidy(name: str) -> str:
    """A catalogue name in title case with its commas set right ("Hospital Santa Barbara ,Complejo…" in the CNH) and
    its periods made commas or dropped ("Hospital de León. Complejo Asistencial…" → "Hospital de León, Complejo…")."""
    s = " ".join(title_es(name or "").split())
    s = re.sub(r"(?<![\w.])([^\W\d_]{3,})\.(?=\s|$)",
               lambda m: m.group(0) if m.group(1).lower() in ABBREVIATIONS else m.group(1) + ",", s)
    return re.sub(r"\s*,\s*", ", ", s).strip(" ,")


def hospital_name(h: dict, munis: dict[str, str]) -> str:
    return f"{tidy(h['name'])} · {munis.get(h['municipality'], h['municipality_name'])}"


def point_name(p: dict, munis: dict[str, str]) -> str:
    centre = tidy(p["centre"]) or tidy(p["service"])
    return f"{p['kind']} {centre} · {munis.get(p['municipality'], p['locality'])}" + (ALL_DAY if p["all_day"] else "")


def site_names(placed: list[dict], at: list[list[int]], name) -> list[str]:
    """One name per site: its first destination open all day, else its first."""
    return [name(placed[next((i for i in idx if placed[i].get("all_day")), idx[0])]) for idx in at]


def shares(values: dict[str, int | None], pops: dict[str, float], cuts: tuple[int, int]) -> dict:
    """Residents beyond each cut ÷ residents of the municipalities with a value (both counted by municipality)."""
    total = sum(pops.get(c) or 0 for c, v in values.items() if v is not None)
    people = [round(sum(pops.get(c) or 0 for c, v in values.items() if v is not None and v > cut)) for cut in cuts]
    return {"minutes": list(cuts), "share": [round(p / total, 4) if total else None for p in people],
            "people": people, "residents": round(total)}


def hex_minutes(weights: list, geoids: list[str], values: dict[str, int | None]) -> list:
    """Population-weighted mean of each hex's municipalities, in whole minutes (None where none has a value)."""
    out = []
    for parts in weights:
        vals = [(values.get(geoids[k]), w) for k, w in parts if values.get(geoids[k]) is not None]
        wsum = sum(w for _, w in vals)
        out.append(round(sum(v * w for v, w in vals) / wsum) if wsum else None)
    return out


def hex_labels(weights: list, geoids: list[str], label_of: dict[str, int]) -> list:
    """Per hex, [the name index most of its residents have nearest], or None."""
    return [held[:1] if held else None for held in held_units(geoids, weights, label_of)]


def compact_names(names: list[str], label_of: dict[str, int]) -> tuple[list[str], dict[str, int]]:
    """Only the names some municipality has nearest, in first-use order."""
    used: dict[int, int] = {}
    for code in sorted(label_of):
        used.setdefault(label_of[code], len(used))
    order = sorted(used, key=used.get)
    return [names[i] for i in order], {c: used[i] for c, i in label_of.items()}


def cut_text(minutes_: int) -> str:
    """A threshold, its number and unit held together by a no-break space (a phone's note wrapped "1 / h")."""
    return f"{minutes_}\u00a0min" if minutes_ < 60 else f"{minutes_ // 60}\u00a0h"


def comparison(lines: list[dict], example: tuple | None, example_name: str) -> Text | str:
    """The note's sentence on how CartoCiudad's times compare with OSRM over OpenStreetMap (osrm_contraste, F69): the
    sample's median ratio, how many of its routes run more than osrm.LONG times OSRM's, and the example's route when
    the sample has it; "" without a sample."""
    r = osrm.ratio(lines)
    if r.median is None:
        return ""
    ex: Text | str = ""
    hit = osrm.lookup(lines).get(example) if example else None
    if hit and hit.get("s"):
        ex = tr(", como la de {o}: {a} min hasta {d}, {b} con OSRM",
                ", such as {o}'s: {a} min to {d}, {b} with OSRM").format(
            o=EXAMPLE_ORIGIN, d=example_name, a=minutes(hit["cc"][1]), b=minutes(hit["s"]))
    return tr(
        "En {n} rutas de muestra, la mediana de esos tiempos es {m} veces la de OSRM sobre OpenStreetMap, pero {k} "
        "pasan de 1,5 veces{ex}.",
        "Over {n} sample routes those times are a median {m} times OSRM's over OpenStreetMap, but {k} are more than "
        "1.5 times as long{ex}.").format(n=r.routes, m=Num(r.median, 2), k=r.long, ex=ex)


def note(th: dict, year: int, compare: Text | str = "", extra: Text | str = "") -> Text:
    a, b = (cut_text(m) for m in th["minutes"])
    sa, sb = (share_text(s) for s in th["share"])
    return tr(
        "Desde la capital de cada municipio, en coche y sin tráfico: el {sa} de los residentes (Padrón {year}, {na} "
        "personas) vive a más de {a} y el {sb} ({nb}) a más de {b}. Los umbrales son del mapa. Los tiempos son los del "
        "servicio de rutas de CartoCiudad (IGN), no medidos. {compare} {extra}",
        "From each municipality's capital, by car and without traffic: {sa} of residents (Padrón {year}, {na} people) "
        "live more than {a} away and {sb} ({nb}) more than {b}. The thresholds are the map's. Times are the "
        "CartoCiudad routing service's (IGN), not measured. {compare} {extra}",
    ).format(sa=sa, sb=sb, a=a, b=b, na=th["people"][0], nb=th["people"][1], year=str(year), compare=compare,
             extra=extra).map(lambda s, _: re.sub(r" {2,}", " ", s).strip())


def lens_record(lens_id: str, values: list, names: list[str], labels: list, th: dict, stats: dict, text: dict) -> dict:
    return {
        "id": lens_id, "group": "life", "format": "duration", "scale": "linear", "higher_is": "bad", "ramp": RAMP,
        "unit": tr("minutos en coche", "minutes by car"), "touch_details": True, "hour_ticks": True,
        "domain": DOMAINS[lens_id], **text,
        "null_label": tr("El servicio de rutas no encuentra camino hasta un hospital",
                         "The routing service finds no way to a hospital"),
        "values": values, "names": names, "labels": labels, "thresholds": th, "stats": stats,
    }


def median_kmh(best: dict[str, tuple | None]) -> float | None:
    speeds = [hp.implied_kmh(b[1], b[0]) for b in best.values() if b and b[0] > 0]
    return round(statistics.median(speeds), 1) if speeds else None


@dataclass
class Destinations:
    """What the lenses are made of, from the interims (destinations()) or a test."""
    hospitals: list[dict]  # placed (health_places.place_hospitals)
    points: list[dict]  # placed (health_places.place_points)
    routes: dict  # routes_index
    geocoded: dict  # the geocoder cache, for the toponym origins
    via_complex: int = 0  # CNH hospitals that took their complex's concierto
    dropped: list[dict] = field(default_factory=list)  # urgent care points left out (health_places.Placing)
    compared: list[dict] = field(default_factory=list)  # osrm_contraste routes


EXAMPLE_ORIGIN = next(iter(osrm.EXAMPLES.values()))
EXAMPLE_CODE = next(iter(osrm.EXAMPLES))
HEX_NAME = tr("El destino que se nombra es el que tiene más cerca la mayoría de los vecinos del hexágono.",
              "The destination named is the one most of the hex's residents have nearest.")


def exceptions_text(hospitals: list[dict]) -> Text:
    """The sentence on the cited exceptions among `hospitals` (health_places.PUBLIC_EXCEPTIONS, named as written
    there) and the prison hospitals left out."""
    names = [hp.PUBLIC_EXCEPTIONS[h["code"]].split(" (")[0] for h in hospitals if h["code"] in hp.PUBLIC_EXCEPTIONS]
    prison = tr("No cuentan los hospitales penitenciarios.", "Prison hospitals do not count.")
    if not names:
        return prison
    return tr("{n} cuenta aunque el catálogo lo da como privado sin concierto: su comunidad lo tiene en la red "
              "pública. {p}", "{n} counts although the catalogue files it as private without concierto: its region "
              "has it in the public network. {p}").format(n=tr(" y ".join(names), " and ".join(names)), p=prison)


def assemble(geoids: list[str], weights: list, munis: hp.Municipalities, pops: dict[str, float], year: int,
             d: Destinations) -> list[dict]:
    """The two lenses from the placed destinations and the cached routes."""
    hospitals, points = d.hospitals, d.points
    h_sites, h_at = hp.sites(hospitals)
    p_sites, p_at = hp.sites(points)
    hb_full = municipal_best(munis, h_sites, d.routes, hp.K_HOSPITAL, d.geocoded)
    pb_full = municipal_best(munis, p_sites, d.routes, hp.K_URGENT, d.geocoded) if p_sites else \
        {c: hp.Best(None, [], None, "capital", munis.centre[c]) for c in munis.codes}
    hb = {c: b.route for c, b in hb_full.items()}
    pb = {c: b.route for c, b in pb_full.items()}
    h_names = site_names(hospitals, h_at, lambda h: hospital_name(h, munis.name))
    p_names = site_names(points, p_at, lambda p: point_name(p, munis.name))

    hosp_min = best_minutes(hb_full)
    hosp_label = {c: b[2] for c, b in hb.items() if b}
    urg_min, urg_label, urg_best = {}, {}, {}
    for c in munis.codes:
        options = [(minutes(b[0]), kind, b) for kind, b in ((0, hb[c]), (1, pb[c])) if b]
        if not options:
            urg_min[c] = urg_best[c] = None
            continue
        m, kind, b = min(options, key=lambda o: (o[0], -o[1]))  # a tie goes to the urgent care point
        urg_min[c], urg_best[c] = m, b
        urg_label[c] = b[2] if kind == 0 else len(h_names) + b[2]

    def stats(best: dict, full: dict, k: int, placed: list[dict], values: dict) -> dict:
        no_route = sorted(munis.name[c] for c, v in values.items() if v is None)
        return {"placed": dict(Counter(x["placed"] for x in placed)), "origins": len(best),
                "kth": sum(1 for b in best.values() if b and b[3] == k - 1), "k": k, "no_route": no_route,
                "toponym": sorted(munis.name[c] for c, b in full.items() if b.origin == "toponym"),
                "median_kmh": median_kmh(best)}

    ex = hb_full.get(EXAMPLE_CODE)
    if ex and ex.route:
        compare = comparison(d.compared, hp.pair(ex.start, h_sites[ex.route[2]]),
                             tidy(hospitals[h_at[ex.route[2]][0]]["name"]))
    else:
        compare = comparison(d.compared, None, "")

    names, label_of = compact_names(h_names, hosp_label)
    th_h = shares(hosp_min, pops, CUTS["hospital"])
    hospital = lens_record(
        "hospital", hex_minutes(weights, geoids, hosp_min), names, hex_labels(weights, geoids, label_of), th_h,
        {**stats(hb, hb_full, hp.K_HOSPITAL, hospitals, hosp_min), "via_complex": d.via_complex}, {
            "name": tr("Hospital", "Hospital"),
            "heading": tr("Hospital público más cercano", "Nearest public hospital"),
            "icon": "l-hospital", "emoji": "🏥", "source": "cnh_hospitales",
            "also_sources": ["cartociudad_salud", "osm_hospitales", "osrm_contraste"],
            "description": tr(
                "Minutos en coche desde la capital de cada municipio hasta el hospital general más cercano de la red "
                "pública: los {n} hospitales generales del Catálogo Nacional de Hospitales {year} que dependen de un "
                "organismo público o tienen concierto de red de utilización pública o sustitutorio. {exceptions} Los "
                "especializados, los de media y larga estancia, los psiquiátricos y los privados con concierto parcial "
                "no cuentan. Tiempo de la ruta por carretera más rápida a los {k} más cercanos en línea recta, según "
                "el servicio de rutas de CartoCiudad (IGN), sin tráfico. Cada hospital está en su posición de "
                "OpenStreetMap cuando su nombre coincide con el del catálogo en algo más que el nombre del pueblo; si "
                "el catálogo lo pone en otro municipio que su nombre corrige, en la de OpenStreetMap de ese municipio; "
                "si no, en la de su dirección según el geocodificador de CartoCiudad o, si ninguno lo encuentra en su "
                "municipio, en la capital del municipio. Los colores van de 0 a 2 h; más allá, el color del final. "
                "{spread} {hex}",
                "Minutes by car from each municipality's capital to the nearest general hospital of the public "
                "network: the {n} general hospitals of the Catálogo Nacional de Hospitales {year} that a public body "
                "runs or that have a public-use network or substitute concierto. {exceptions} Specialised, long-stay "
                "and mental health hospitals, and private ones with a partial concierto, do not count. Time of the "
                "fastest road route to the {k} nearest in a straight line, as estimated by the CartoCiudad routing "
                "service (IGN), without traffic. Each hospital is at its OpenStreetMap position when its name matches "
                "the catalogue's in more than the town's name; when the catalogue puts it in another municipality "
                "that its name corrects, at the OpenStreetMap one of that municipality; otherwise at its address as "
                "the CartoCiudad geocoder finds it or, when neither finds it in its municipality, at the "
                "municipality's capital. Colours run from 0 to 2 h; beyond, the end colour. {spread} {hex}").format(
                n=len(hospitals), year=str(CNH_YEAR), k=hp.K_HOSPITAL, spread=SPREAD, hex=HEX_NAME,
                exceptions=exceptions_text(hospitals)),
            "note": note(th_h, year, compare),
        })

    all_names = h_names + p_names
    names, label_of = compact_names(all_names, urg_label)
    th_u = shares(urg_min, pops, CUTS["urgent_care"])
    count = {f: sum(1 for p in points if p.get(f)) for f in ("all_day", "nursing", "on_call")}
    urgent = lens_record(
        "urgent_care", hex_minutes(weights, geoids, urg_min), names, hex_labels(weights, geoids, label_of), th_u,
        {**stats(pb, pb_full, hp.K_URGENT, points, urg_min), "median_kmh": median_kmh(urg_best),
         "dropped": len(d.dropped), **count}, {
            "name": tr("Urgencias", "Urgent care"),
            "heading": tr("Urgencias más cercanas", "Nearest urgent care"),
            "icon": "l-urgent-care", "emoji": "🚑", "source": "sanidad_urgencias",
            "also_sources": ["cnh_hospitales", "cartociudad_salud", "osrm_contraste"],
            "description": tr(
                "Minutos en coche desde la capital de cada municipio hasta el punto de urgencias más cercano: uno de "
                "los {n} puntos de atención urgente extrahospitalaria del catálogo del Ministerio de Sanidad (PAC, "
                "SUAP, CAC, SAR, CUAP…; sin las guardias de sábado, que abren solo esas mañanas) o un hospital general "
                "público de la lente Hospital, el que esté antes. El catálogo de hospitales no dice cuáles tienen "
                "servicio de urgencias: aquí se cuenta que todos los generales públicos lo tienen. Tiempo de la ruta "
                "por carretera más rápida a los {k} puntos más cercanos en línea recta, según el servicio de rutas de "
                "CartoCiudad (IGN), sin tráfico. Cada punto está en su dirección según el geocodificador de "
                "CartoCiudad; si no la encuentra, en el núcleo de población que da el catálogo, y en la capital del "
                "municipio solo cuando ese núcleo es la capital. Un punto de otro núcleo que el geocodificador no "
                "encuentra queda fuera. Los colores van de 0 a 20 min; más allá, el color del final. {spread} {hex}",
                "Minutes by car from each municipality's capital to the nearest urgent care: one of the {n} "
                "out-of-hours urgent care points of the Ministry of Health's catalogue (PAC, SUAP, CAC, SAR, "
                "CUAP…; without the Saturday-morning ones) or a public general hospital of the Hospital lens, "
                "whichever is closer. The hospital catalogue does not say which hospitals have an emergency "
                "department: here every public general hospital is taken to have one. Time of the fastest road route "
                "to the {k} nearest points in a straight line, as estimated by the CartoCiudad routing service (IGN), "
                "without traffic. Each point is at its address as the CartoCiudad geocoder finds it; failing that, at "
                "the population centre the catalogue gives, and at the municipality's capital only when that centre "
                "is the capital. A point in another centre the geocoder does not find is left out. Colours run from "
                "0 to 20 min; beyond, the end colour. {spread} {hex}").format(
                n=len(points), k=hp.K_URGENT, spread=SPREAD, hex=HEX_NAME),
            "note": note(th_u, year, compare, tr(
                "La mayoría de estos puntos abre solo por la tarde, de noche y en fin de semana: {a} de {n} abren las "
                "24 horas y llevan «24 h» en su nombre. {e} dan solo cuidados de enfermería y {c} tienen el médico "
                "localizado, fuera del centro, parte del horario.{dropped}",
                "Most of these points open only evenings, nights and weekends: {a} of {n} open round the clock and "
                "carry «24 h» in their name. {e} give only nursing care and {c} have the doctor on call, away from "
                "the centre, for part of their hours.{dropped}").format(
                a=count["all_day"], n=len(points), e=count["nursing"], c=count["on_call"],
                dropped=tr(" {d} puntos de un núcleo que el geocodificador no encuentra no cuentan.",
                           " {d} points in a centre the geocoder does not find do not count.").format(d=len(d.dropped))
                if d.dropped else "")),
        })
    urgent["null_label"] = tr("El servicio de rutas no encuentra camino hasta urgencias",
                              "The routing service finds no way to urgent care")
    return [hospital, urgent]


def destinations(munis: hp.Municipalities) -> Destinations:
    """The placed hospitals and urgent care points, the cached routes and geocoder answers, the CNH hospitals that took
    their complex's concierto and the OSRM comparison, from the interims."""
    cnh = load_interim("cnh_hospitales")
    geo = load_interim("cartociudad_salud")
    hospitals = hp.place_hospitals(cnh["hospitals"], load_interim("osm_hospitales")["hospitals"], geo["geocoded"],
                                   munis)
    points = hp.place_points(load_interim("sanidad_urgencias")["points"], geo["geocoded"], munis)
    return Destinations(hospitals.placed, points.placed, routes_index(geo["routes"]), geo["geocoded"],
                        cnh["via_complex"], points.dropped, load_interim("osrm_contraste")["routes"])


def lenses(world: dict, weights: list, municipalities: list[dict], pops: list, year: int
           ) -> tuple[list[dict], dict[str, dict]]:
    """The Hospital and Urgent care lenses, and their places_from files by name (FILES); `pops` is aligned with
    world["counties"] (the Padrón of `year`)."""
    munis = hp.Municipalities(municipalities)
    geoids = world["counties"]
    d = destinations(munis)
    out = assemble(geoids, weights, munis, {g: p for g, p in zip(geoids, pops) if p is not None}, year, d)
    for lens in out:
        s = lens["stats"]
        print(f"    {lens['id']}: placed {s['placed']}, best at candidate {s['k']} for {s['kth']} of {s['origins']}, "
              f"no route {len(s['no_route'])}, from a toponym {len(s['toponym'])}, median {s['median_kmh']} km/h; "
              f"beyond {lens['thresholds']['minutes']} min: {lens['thresholds']['people']} of "
              f"{lens['thresholds']['residents']} residents")
    big = [f"{munis.name[x['municipality']]} ({x['name'] if 'class' in x else x['centre']})"
           for x in d.hospitals + d.points if x["placed"] == "capital" and area_km2(munis, x["municipality"]) > 100]
    if big:
        print(f"    {len(big)} destinations at the capital of a municipality over 100 km²: {', '.join(big[:20])}"
              f"{' …' if len(big) > 20 else ''}")
    files = {}
    for lens in out:
        files[FILES[lens["id"]]] = places_file(lens.pop("names"), lens.pop("labels"))
        lens["places_from"] = FILES[lens["id"]]
    return out, files


def area_km2(munis: hp.Municipalities, code: str) -> float:
    shape = munis.shape[code]
    kx, ky = lonlat_scale(munis.centre[code][1])
    return abs(sum(ring_area(r) for r in shape.rings)) * kx * ky


# ------------------------------------------------------------------ check


def check_lenses(by_id: dict) -> list[tuple[str, str]]:
    out = []
    missing = [i for i in LENS_IDS if i not in by_id]
    if missing:
        return [("FAIL", f"coverage lenses missing from lenses.json: {missing}")]
    for lid in LENS_IDS:
        lens = by_id[lid]
        vals, labels, names = lens["values"], lens["labels"], lens["names"]
        bad = [v for v in vals if v is not None and not 0 <= v <= MAX_MIN]
        if bad:
            out.append(("FAIL", f"{lid}: {len(bad)} values outside 0..{MAX_MIN} min, e.g. {bad[:3]}"))
        off = [c for c, l in enumerate(labels) if l and not all(0 <= k < len(names) for k in l)]
        if off:
            out.append(("FAIL", f"{lid}: {len(off)} hexes label a name outside names ({off[:3]})"))
        th = lens["thresholds"]
        want = [round(p / th["residents"], 4) if th["residents"] else None for p in th["people"]]
        if want != th["share"]:
            out.append(("FAIL", f"{lid}: thresholds.share {th['share']} is not people ÷ residents {want}"))
        s = lens["stats"]
        out.append(("NOTE", f"{lid}: destinations placed by {s['placed']}"))
        kth = s["kth"] / s["origins"] if s["origins"] else 0
        out.append(("WARN" if kth > KTH_WARN else "NOTE",
                    f"{lid}: {s['kth']} of {s['origins']} municipalities ({kth:.1%}) find their best at candidate "
                    f"{s['k']}{' (raise K)' if kth > KTH_WARN else ''}"))
        out.append(("NOTE", f"{lid}: {len(s['no_route'])} municipalities without a road route"
                            f"{': ' + ', '.join(s['no_route'][:12]) if s['no_route'] else ''}; "
                            f"{len(s.get('toponym', []))} routed from their toponym"
                            f"{': ' + ', '.join(s['toponym'][:12]) if s.get('toponym') else ''}; median implied "
                            f"speed {s['median_kmh']} km/h"))
    h, u = by_id["hospital"]["values"], by_id["urgent_care"]["values"]
    worse = [c for c, (a, b) in enumerate(zip(h, u)) if a is not None and b is not None and b > a]
    if worse:
        out.append(("FAIL", f"urgent_care is above hospital in {len(worse)} hexes ({worse[:5]})"))
    out.append(("NOTE", f"hospital: {by_id['hospital']['stats'].get('via_complex')} CNH hospitals took their "
                        "complex's concierto (DC)"))
    return out


def check_routes(rows: list[list], routes: dict) -> list[tuple[str, str]]:
    """Routes no faster than FASTEST_KMH along the straight line (less the snapping slack); the ones shorter than it
    stopped short of their destination and must count as not found (`routes`, as the lenses read them)."""
    short, used, fast = [], [], []
    for r in rows:
        if r[4] is None:
            continue
        key = hp.pair(r[:2], r[2:4])
        km = hp.straight_km(key)
        if hp.stops_short(key, r[4]):
            short.append(f"{r[:4]} {r[4]} m for {km:.1f} km")
            if routes.get(key) is not None:
                used.append(short[-1])
        elif r[5] < km / FASTEST_KMH * 3600 - SNAP_S:
            fast.append(f"{r[:4]} {r[5]} s for {km:.1f} km")
    out = []
    if short:
        out.append(("NOTE", f"cartociudad_salud: {len(short)} routes stopped short of their destination (shorter than "
                            f"the straight line), counted as not found: {short[:3]}"))
    if used:
        out.append(("FAIL", f"cartociudad_salud: {len(used)} routes shorter than the straight line are read as found, "
                            f"e.g. {used[:2]}"))
    if fast:
        out.append(("FAIL", f"cartociudad_salud: {len(fast)} routes faster than {FASTEST_KMH} km/h in a straight line, "
                            f"e.g. {fast[:2]}"))
    return out


def check_places(munis: hp.Municipalities, placed: list[dict]) -> list[tuple[str, str]]:
    """FAIL a destination more than OUTSIDE_KM outside its municipality; WARN two hospitals of different complexes at
    one position (an OSM or geocoder answer taken twice), unless both fell back to the capital."""
    far = [f"{d.get('name') or d.get('centre')} ({d['municipality']}, {d['placed']})" for d in placed
           if munis.outside_km(d["municipality"], d["lonlat"]) > hp.OUTSIDE_KM]
    out = [("FAIL", f"{len(far)} destinations more than {hp.OUTSIDE_KM:g} km outside their municipality: {far[:4]}")] \
        if far else []
    at: dict[tuple, list[dict]] = {}
    for d in placed:
        if "class" in d and d["placed"] != "capital":
            at.setdefault(tuple(d["lonlat"]), []).append(d)
    shared = [" + ".join(h["name"] for h in hs) for hs in at.values()
              if len({h.get("complex") or h["code"] for h in hs}) > 1]
    if shared:
        out.append(("WARN", f"{len(shared)} positions hold hospitals of different complexes: {shared[:4]}"))
    return out


def check_left_out(munis: hp.Municipalities, d: Destinations, cnh: list[dict]) -> list[tuple[str, str]]:
    """NOTE the general hospitals outside the public network that sit in a municipality more than CUTS' first
    urgent care threshold from its public hospital: a reader may ask why they do not count."""
    best = municipal_best(munis, hp.sites(d.hospitals)[0], d.routes, hp.K_HOSPITAL, d.geocoded)
    far = [f"{h['name']} ({munis.name[h['municipality']]}, {minutes(b.route[0])} min)" for h in hp.left_out(cnh)
           if (b := best.get(h["municipality"])) and b.route and minutes(b.route[0]) > CUTS["urgent_care"][0]]
    return [("NOTE", f"{len(far)} general hospitals outside the public network sit in a municipality more than "
                     f"{CUTS['urgent_care'][0]} min from a public one: {', '.join(far)}")] if far else []


def check_dropped(dropped: list[dict]) -> list[tuple[str, str]]:
    """NOTE the urgent care points left out: their locality is not the capital and the geocoder does not find it."""
    if not dropped:
        return []
    listed = ", ".join(f"{p['centre']} ({p['locality']})" for p in dropped[:20])
    return [("NOTE", f"{len(dropped)} urgent care points left out (locality not the capital, not found by the "
                     f"geocoder): {listed}{' …' if len(dropped) > 20 else ''}")]


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return []
    by_id = {l["id"]: l for l in json.loads(path.read_text())["lenses"]}
    if not any(i in by_id for i in LENS_IDS):
        return [("NOTE", "coverage lenses not built (Spain only: build --country es)")]
    for lid in LENS_IDS:  # the names and labels, as the browser has them once the lens opens
        if (f := Path(web_dir) / f"{by_id.get(lid, {}).get('places_from')}.json").exists():
            by_id[lid] = {**by_id[lid], **json.loads(f.read_text())}
    out = check_lenses(by_id)
    if stale(CNH_YEAR):
        out.append(("NOTE", f"Catálogo Nacional de Hospitales {CNH_YEAR}: a newer edition may be out (sanidad.py)"))
    # The routes and destinations are in the interims, not in web_dir: checked only for the country's own web data
    # (never for a test's synthetic folder), when they are at hand.
    own = Path(web_dir).resolve() == store_web_dir().resolve()
    if own and all((interim_dir() / f"{n}.json").exists() for n in SOURCES):
        munis = hp.Municipalities(load_interim("siane")["municipalities"])
        d = destinations(munis)
        out += check_routes(load_interim("cartociudad_salud")["routes"], d.routes)
        out += check_places(munis, d.hospitals + d.points) + check_dropped(d.dropped)
        out += check_left_out(munis, d, load_interim("cnh_hospitales")["hospitals"])
    else:
        out.append(("NOTE", "coverage lenses: interims not at hand, routes and destinations not checked"))
    if not any(lv == "FAIL" for lv, _ in out):
        th = by_id["hospital"]["thresholds"], by_id["urgent_care"]["thresholds"]
        out.append(("PASS", f"coverage lenses: hospital beyond {th[0]['minutes']} min {th[0]['share']}, urgent care "
                            f"beyond {th[1]['minutes']} min {th[1]['share']}"))
    return out

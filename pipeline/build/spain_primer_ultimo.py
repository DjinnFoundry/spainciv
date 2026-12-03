"""The first and the last train of the day at every station (`primer_ultimo.json`) and the day trip of «De A a B»
(`ida_vuelta.json`): can one go there and come back the same day, and how long is there (DECISIONS A244, E544-E546).

* **The traveller's day** runs from DAY_START (03:00) to 03:00 the next morning: no train of the feeds leaves in the
  hours around it (check). The timetable's own 00:xx departures are the tail of the night before; its 24:xx ones and
  the next day's trips that leave before 03:00 (horarios_tren `night`, F222), 24 h later, belong to the day.
* **Span** of a station of transit.json (its stops, as clustered there): the first boardable departure from DAY_START,
  and the last before DAY_START the next morning, in minutes of the service day (the last may be 1440 or more).
* **Day trip** (E545): the profiles of spain_tren_coche read in full (csa.Profiles.options, start walks included),
  over the day's trips and the night ones, so a way back can be the last train of a station's span.
  Out, the journey that leaves at DAY_START or later and arrives first; back, the one that leaves last. With Madrid,
  from the stops of each station of transit.json to any stop of the municipality of Madrid (`to_*`), and from them to
  the station by the reversed timetable (`from_*`). Between two other urban areas of tren_coche.json, from the stops
  inside one's SIANE municipality to those inside the other's, both ways, so the way back ends where the way out began.

Nothing is routed in the browser: web/js/ext/trenCoche/idaVuelta.js reads the arrays and works out the stay.
"""

from __future__ import annotations

import gzip
import json
import math
from datetime import date
from pathlib import Path

from ..core.csa import profile, reversed_connections
from ..core.gtfs import clock
from ..core.lang import tr
from ..core.store import load_interim, load_web, write_web
from ..countries import active
from ..sources.es.trenes import NIGHT_END
from . import spain_transit as T

SPANS, TRIPS = "primer_ultimo.json", "ida_vuelta.json"
REQUIRES = ["_world", "siane", "horarios_tren", "transit.json", "tren_coche.json"]
PRODUCES = [SPANS, TRIPS]
COUNTRIES = ("es",)

DAY_START = NIGHT_END  # seconds: the traveller's day starts at 03:00 (E544)
DAY = 24 * 3600
GAP_MIN = 60  # check: no boardable departure this many minutes either side of DAY_START
MIN_STAY_MIN = 120  # time there for «Da para ir y volver en el día» (map convention, E546)
SPANS_BUDGET, TRIPS_BUDGET = 20_000, 100_000  # bytes gzipped


# ------------------------------------------------------------------ spans


def boardable(trips: list):
    """(stop, departure seconds) of every call where one can board a train (not its last call), as T.boardings."""
    for *_, calls in trips:
        for stop, _arr, dep, board, _alight in calls[:-1]:
            if board:
                yield stop, dep


def shifted(night: list) -> list:
    """The next day's trips (`night`) in seconds of the day's service day: 24 h later."""
    return [[*head, [[s, a + DAY, d + DAY, b, al] for s, a, d, b, al in calls]] for *head, calls in night]


def spans(trips: list, night: list, stations: list[dict]) -> list[list[int] | None]:
    """[first, last] minutes of the service day of each station (its `stops`), or null without a departure in the
    traveller's day: first, the earliest boardable departure from DAY_START; last, the latest before DAY_START the
    next morning, among the day's departures and the next day's (`night`, + 24 h)."""
    first: dict[str, int] = {}
    last: dict[str, int] = {}
    for stop, dep in boardable(trips):
        if DAY_START <= dep < DAY_START + DAY:
            first[stop] = min(first.get(stop, dep), dep)
            last[stop] = max(last.get(stop, dep), dep)
    for stop, dep in boardable(shifted(night)):
        if dep < DAY_START + DAY:
            last[stop] = max(last.get(stop, -1), dep)
    out = []
    for st in stations:
        f = [first[s] for s in st["stops"] if s in first]
        out.append([min(f) // 60, max(last[s] for s in st["stops"] if s in last) // 60] if f else None)
    return out


def gap(trips: list, night: list) -> tuple[int | None, int | None]:
    """(latest departure before DAY_START, earliest from it), seconds of a clock day, over the day's boardable
    departures (24:xx as 00:xx) and the next day's night ones: the hours without trains around DAY_START. None for a
    side with no departure."""
    clocks = [dep % DAY for _, dep in boardable(trips + night)]
    return max((c for c in clocks if c < DAY_START), default=None), min((c for c in clocks if c >= DAY_START), default=None)


def night_clock(seconds: int | None) -> str:
    """A time of the service day as a clock, with "(+1 day)" from 24:00 on; "none" for None."""
    if seconds is None:
        return "none"
    return clock(seconds % DAY) + (" (+1 day)" if seconds >= DAY else "")


def night_of(tt: dict) -> list:
    """The interim's next-day trips; a horarios_tren processed before F222 (no `night`, or the old {stop: seconds})
    is an error, not an empty night."""
    if not isinstance(tt.get("night"), list) or "night_date" not in tt:
        raise ValueError("horarios_tren was processed before F222 (no night trips): run "
                         "process horarios_tren --country es")
    return tt["night"]


# ------------------------------------------------------------------ day trips


def options(prof, stops, back: bool = False) -> list[tuple[int, int]]:
    """(departure, arrival) seconds of every journey of the profile from any of `stops`, start walks included; with
    `back`, a profile of the reversed timetable, whose journeys are turned forward (from the targets to the stop)."""
    return [(-arr, -dep) if back else (dep, arr) for s in stops for dep, arr, _walk, _e in prof.options(s)]


def earliest(opts: list[tuple[int, int]], not_before: int = DAY_START) -> tuple[int, int] | None:
    """The journey that leaves at `not_before` or later and arrives first (the latest such departure on a tie)."""
    ok = [o for o in opts if o[0] >= not_before]
    return min(ok, key=lambda o: (o[1], -o[0])) if ok else None


def latest(opts: list[tuple[int, int]], not_before: int = DAY_START) -> tuple[int, int] | None:
    """The journey that leaves last, from `not_before` on (the earliest arrival on a tie)."""
    ok = [o for o in opts if o[0] >= not_before]
    return max(ok, key=lambda o: (o[0], -o[1])) if ok else None


def minutes(j: tuple[int, int] | None) -> list[int] | None:
    """[departure, arrival] in minutes of the service day, as the timetable's clock writes them (floored)."""
    return None if j is None else [j[0] // 60, j[1] // 60]


def madrid_rows(fwd, back, stations: list[dict], madrid: set[str]) -> dict[str, list]:
    """to_first, to_last (station → Madrid) and from_first, from_last (Madrid → station) of each station; null for a
    station of Madrid's and where there is no such journey."""
    rows = {k: [] for k in ("to_first", "to_last", "from_first", "from_last")}
    for st in stations:
        own = any(s in madrid for s in st["stops"])
        to = [] if own else options(fwd, st["stops"])
        frm = [] if own else options(back, st["stops"], back=True)
        for key, opts, pick in (("to_first", to, earliest), ("to_last", to, latest),
                                ("from_first", frm, earliest), ("from_last", frm, latest)):
            rows[key].append(minutes(pick(opts)))
    return rows


def pair_matrix(scan, targets: list[set[str] | None]) -> tuple[list, list]:
    """(first, last), row-major a*n+b: the journeys from area a's municipal stops to area b's (`targets`, None for
    Madrid, which is left out), the one that arrives first and the one that leaves last."""
    n = len(targets)
    first, last = [None] * (n * n), [None] * (n * n)
    for b, tb in enumerate(targets):
        if tb is None:
            continue
        prof = scan(tb)
        for a, ta in enumerate(targets):
            if ta is None or a == b:
                continue
            opts = options(prof, sorted(ta))
            first[a * n + b], last[a * n + b] = minutes(earliest(opts)), minutes(latest(opts))
    return first, last


def stay(out: list[int] | None, back: list[int] | None) -> int | None:
    """Minutes between the first arrival out and the last departure back; None when either is missing."""
    return None if out is None or back is None else back[0] - out[1]


# ------------------------------------------------------------------ texts


def texts(day: date, night_date: date | None, gaps: tuple[int | None, int | None]) -> dict:
    when = T.day_text(day)
    params = dict(when=when, change=T.CHANGE_MIN, hours=MIN_STAY_MIN // 60)
    if night_date is None:
        last = tr("el último, la última antes de las 03:00 de la madrugada siguiente que el horario del {when} escribe "
                  "pasada la medianoche; el fichero de un operador acaba ese día, así que no se leen los trenes del "
                  "día siguiente",
                  "its last, the last before 03:00 the next morning that the timetable of {when} writes after "
                  "midnight; one operator's file ends that day, so the next day's trains are not read").format(**params)
    else:
        last = tr("el último, la última antes de las 03:00 de la madrugada siguiente, con los trenes que el horario del "
                  "{next} escribe pasada la medianoche",
                  "its last, the last before 03:00 the next morning, with the trains that the timetable of {next} writes "
                  "after midnight").format(next=T.day_text(night_date))
    lo, hi = gaps  # a side with no departure: from midnight, or to the next one
    params.update(a="00:00" if lo is None else clock(lo), b="24:00" if hi is None else clock(hi))
    rules = {
        "span": tr("El primer tren de una estación es la primera salida del {when} desde las 03:00 en la que se puede "
                   "subir; ", "A station's first train is the first departure on {when} from 03:00 on where one can "
                   "board; ").format(**params) + last + tr(
            ". De {a} a {b} no sale ningún tren de estos horarios, así que el día del viajero empieza a las 03:00, una convención del mapa. Las salidas del {when} antes de "
            "esa hora son la cola de la noche anterior: cuentan entre los trenes del día, pero nunca como el primero.",
            ". No train in these timetables leaves from {a} to {b}, so the traveller's day starts at 03:00, a map convention. Departures on {when} before that hour are the "
            "tail of the night before: they count among the day's trains, but never as the first.").format(**params),
        "day": tr(
            "Ida y vuelta en el día con el horario del {when}. A la ida, el viaje que sale desde las 03:00 y llega "
            "antes; a la vuelta, el que sale más tarde. Con Madrid, entre la estación del tren de la fila y cualquier "
            "estación del término de Madrid. Entre dos áreas urbanas, entre estaciones de los dos municipios en los dos "
            "sentidos, para que la vuelta acabe donde empezó la ida: por eso la ida puede salir de otra estación que "
            "la del tren de la fila. Con los mismos {change} minutos para cambiar de tren y los mismos paseos entre "
            "estaciones que la lente. La vuelta puede ser un tren del día siguiente antes de las 03:00, como el último "
            "tren de una estación.",
            "A return trip in the day on the timetable of {when}. Out, the journey that leaves from 03:00 on and "
            "arrives first; back, the one that leaves last. With Madrid, between the station of the train row and any "
            "station of the municipality of Madrid. Between two urban areas, between stations of the two "
            "municipalities both ways, so that the way back ends where the way out began: that is why the way out may "
            "leave from another station than the train row's. With the same {change} minutes to change trains and the "
            "same walks between stations as the lens. The way back may be a train of the next day before 03:00, as a "
            "station's last train may.").format(**params),
        "stay": tr(
            "El tiempo allí va de la llegada del primer tren de ida a la salida del último de vuelta, en la estación, "
            "sin contar el camino hasta ella ni desde ella. Si la vuelta sale menos de {change} minutos después de la "
            "llegada, no da tiempo a cambiar de tren, la regla de la lente; esa vuelta puede empezar en el mismo tren de "
            "la ida, que sigue su camino. Con {hours} horas allí o más, da para ir y volver en el día: es una convención "
            "del mapa. Una vuelta que llega pasada la medianoche cuenta, y las cifras exactas "
            "lo dicen. Es el horario publicado: no cuenta retrasos, trenes llenos ni obras.",
            "The time there runs from the arrival of the first train out to the departure of the last one back, at "
            "the station, without the way to it or from it. If the way back leaves less than {change} minutes after "
            "the arrival, there is no time to change trains, the lens's rule; that way back may start on the train the "
            "way out came on, as it goes on. With {hours} hours there or more, a return trip in the day works: that is "
            "a map convention. A way back that arrives after midnight counts, and the exact "
            "figures say so. It is the published timetable: delays, sold-out trains and works are not counted.",
        ).format(**params),
    }
    return {"rules": rules}


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    proj = active().world_projection(world)
    tt = load_interim("horarios_tren")
    munis = load_interim("siane")["municipalities"]
    transit = load_web("transit.json", texts=True)
    tc = load_web("tren_coche.json")
    stops, trips, night = tt["stops"], tt["trips"], night_of(tt)
    day = date.fromisoformat(tt["date"])
    night_date = date.fromisoformat(tt["night_date"]) if tt["night_date"] else None
    stations = transit["stations"]
    xy = {s: proj(v[1], v[2]) for s, v in stops.items()}
    conns = T.connections(trips + shifted(night))
    walks = T.stop_walks(stops)
    scan = lambda cs, targets: profile(cs, targets, T.CHANGE_MIN * 60, walks)  # noqa: E731

    gaps = gap(trips, night)
    tx = texts(day, night_date, gaps)
    head = {"version": 1, "vintage": transit["vintage"], "date": tt["date"]}

    span = spans(trips, night, stations)
    write_web(SPANS, {**head, "sources": ["horarios_tren"], "night_date": tt["night_date"],
                      "params": {"day_start_min": DAY_START // 60}, "stations": span,
                      "rules": {"span": tx["rules"]["span"]}})

    madrid = T.municipal_stops(munis, proj, xy, T.MADRID)
    rows = madrid_rows(scan(conns, madrid), scan(reversed_connections(conns), madrid), stations, madrid)
    ids = [a["id"] for a in tc["areas"]]
    targets = [None if i == T.MADRID else T.municipal_stops(munis, proj, xy, i) for i in ids]
    first, last = pair_matrix(lambda tg: scan(conns, tg), targets)
    write_web(TRIPS, {**head, "sources": ["horarios_tren", "siane"],
                      "params": {"day_start_min": DAY_START // 60, "min_stay_min": MIN_STAY_MIN,
                                 "change_min": T.CHANGE_MIN},
                      "madrid": rows, "areas": ids, "first": first, "last": last,
                      "rules": {"day": tx["rules"]["day"], "stay": tx["rules"]["stay"]}})

    n = len(ids)
    late = sum(1 for s in span if s and s[1] >= 1440)
    there = [stay(o, b) for o, b in zip(rows["to_first"], rows["from_last"])]
    pairs = [stay(first[a * n + b], last[b * n + a]) for a in range(n) for b in range(n)
             if a != b and targets[a] is not None and targets[b] is not None]
    print(f"    {tt['date']} (night {tt['night_date']}, {len(night)} trips): no train from {night_clock(gaps[0])} to "
          f"{night_clock(gaps[1])}; "
          f"{sum(s is not None for s in span)} of {len(span)} stations with a span, {late} with the last after midnight")
    print(f"    day trips to Madrid: {sum(s is not None for s in there)} stations both ways, "
          f"{sum(s is not None and s >= 0 for s in there)} with a stay of 0 or more, "
          f"{sum(s is not None and s >= MIN_STAY_MIN for s in there)} of {MIN_STAY_MIN} min or more; area pairs: "
          f"{sum(s is not None for s in pairs)} of {len(pairs)} both ways, {sum(s is not None and s >= 0 for s in pairs)} "
          f"of 0 or more, {sum(s is not None and s >= MIN_STAY_MIN for s in pairs)} of {MIN_STAY_MIN} min or more")


# ------------------------------------------------------------------ check


def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def _gap_problems() -> list[tuple[str, str]]:
    """The hours around DAY_START against the timetable's interim, when it is at hand."""
    try:
        tt = load_interim("horarios_tren")
    except FileNotFoundError:
        return [("NOTE", f"{SPANS}: horarios_tren not processed, the night gap is not checked")]
    lo, hi = gap(tt["trips"], night_of(tt))
    if lo is None or hi is None:
        return [("NOTE", f"{SPANS}: no train leaves " + ("before" if lo is None else "from") + f" {clock(DAY_START)}")]
    if lo > DAY_START - GAP_MIN * 60 or hi < DAY_START + GAP_MIN * 60:
        return [("FAIL", f"{SPANS}: a train leaves at {clock(lo)} or {clock(hi)}, within {GAP_MIN} min of "
                         f"{clock(DAY_START)}, where the traveller's day starts")]
    return [("NOTE", f"{SPANS}: no train leaves from {clock(lo)} to {clock(hi)}")]


def _check_spans(doc: dict, transit: dict) -> tuple[list[str], list[tuple[str, str]]]:
    bad, notes = [], []
    st, sp = transit["stations"], doc["stations"]
    start = doc["params"]["day_start_min"]
    if len(sp) != len(st):
        return [f"{len(sp)} spans for {len(st)} stations of transit.json"], notes
    for k, s in enumerate(sp):
        if s is None:
            if sum(st[k]["trains"]):
                bad.append(f"{st[k]['name']} has trains and no span")
        elif not start <= s[0] <= s[1] < start + 1440:
            bad.append(f"{st[k]['name']} span {s} outside the traveller's day")
    if bad:
        return bad[:5] + ([f"and {len(bad) - 5} more"] if len(bad) > 5 else []), notes
    shown = [(s, st[k]["name"]) for k, s in enumerate(sp) if s]
    early, late = min(shown, key=lambda x: x[0][0]), max(shown, key=lambda x: x[0][1])
    notes.append(("NOTE", f"{SPANS}: {len(shown)} stations with a span, {sum(s[1] >= 1440 for s, _ in shown)} with the "
                          f"last train after midnight; earliest first {early[1]} {clock(early[0][0] * 60)}, latest "
                          f"last {late[1]} {night_clock(late[0][1] * 60)}"))
    return bad, notes


def _journey_problems(doc: dict, tc: dict, transit: dict) -> list[str]:
    """Order, start of day, Madrid's shortest journeys (an invariant: none of ours of the day is shorter; the next
    day's night trains, from 24:00 on, are not in tren_coche.json) and the speed limit."""
    bad = []
    start, n = doc["params"]["day_start_min"], len(doc["areas"])
    st = transit["stations"]
    at = lambda k: (st[k]["x"], st[k]["y"])  # noqa: E731
    in_madrid = [at(k) for k, s in enumerate(st) if s.get("madrid")]
    area_st = {a["id"]: [at(k) for k in a["stations"]] for a in tc["areas"]}

    def fast(j, starts, ends) -> bool:
        """Faster than FASTEST_KMH in a straight line, a minute of slack for the clock's rounding."""
        return bool(ends) and (j[1] - j[0] + 1) * 60 < min(math.dist(p, q) for p in starts for q in ends) / T.FASTEST_KMH * 3600

    for key, js in [*((f"madrid.{k}", v) for k, v in doc["madrid"].items()), ("first", doc["first"]), ("last", doc["last"])]:
        wrong = [i for i, j in enumerate(js) if j is not None and not (start <= j[0] <= j[1])]
        if wrong:
            bad.append(f"{key}: {len(wrong)} journeys that leave before {clock(start * 60)} or arrive before they leave")
    for way, short in (("to", tc["madrid_to"]), ("from", tc["madrid_from"])):
        for which in ("first", "last"):
            js = doc["madrid"][f"{way}_{which}"]
            odd = [st[k]["name"] for k, j in enumerate(js) if j is not None and
                   (j[0] < 1440 and (short[k] is None or j[1] - j[0] < short[k][0] - 1) or fast(j, [at(k)], in_madrid))]
            if odd:
                bad.append(f"madrid.{way}_{which}: {len(odd)} journeys shorter than the day's shortest or faster than "
                           f"{T.FASTEST_KMH} km/h, e.g. {odd[:3]}")
    for key in ("first", "last"):
        odd = [f"{doc['areas'][i // n]}→{doc['areas'][i % n]}" for i, j in enumerate(doc[key])
               if j is not None and fast(j, area_st[doc["areas"][i // n]], area_st[doc["areas"][i % n]])]
        if odd:
            bad.append(f"{key}: {len(odd)} pairs faster than {T.FASTEST_KMH} km/h, e.g. {odd[:3]}")
    return bad


def _stays(doc: dict) -> str:
    n, m, least = len(doc["areas"]), doc["madrid"], doc["params"]["min_stay_min"]
    there = [stay(o, b) for o, b in zip(m["to_first"], m["from_last"])]
    pairs = [stay(doc["first"][a * n + b], doc["last"][b * n + a]) for a in range(n) for b in range(n) if a != b]
    count = lambda xs, f: sum(1 for x in xs if x is not None and f(x))  # noqa: E731
    return (f"{TRIPS}: to Madrid and back, {count(there, lambda x: True)} stations both ways, "
            f"{count(there, lambda x: x >= least)} with {least} min there or more; area pairs, "
            f"{count(pairs, lambda x: True)} both ways, {count(pairs, lambda x: x >= 0)} with a stay of 0 or more, "
            f"{count(pairs, lambda x: x >= least)} with {least} min or more")


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    world = web_dir / "world.json"
    if not (world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"):
        return []
    out, bad = [], []
    for name in PRODUCES:
        if not (web_dir / name).exists():
            out.append(("NOTE", f"{name}: missing (the first and last train and the day trip are off)"))
    if out:
        return out
    transit = json.loads((web_dir / "transit.json").read_text())
    tc = json.loads((web_dir / "tren_coche.json").read_text())
    spans_doc = json.loads((web_dir / SPANS).read_text())
    doc = json.loads((web_dir / TRIPS).read_text())
    if spans_doc["params"]["day_start_min"] != DAY_START // 60 or doc["params"]["day_start_min"] != DAY_START // 60:
        bad.append(f"day_start_min is not {DAY_START // 60}")
    span_bad, notes = _check_spans(spans_doc, transit)
    bad += span_bad
    out += notes + _gap_problems()
    ns, n = len(transit["stations"]), len(doc["areas"])
    if any(len(v) != ns for v in doc["madrid"].values()):
        bad.append(f"the madrid arrays are not one per station of transit.json ({ns})")
    if doc["areas"] != [a["id"] for a in tc["areas"]]:
        bad.append("areas differ from tren_coche.json's")
    if len(doc["first"]) != n * n or len(doc["last"]) != n * n:
        bad.append(f"first / last are not {n}² long")
    if not bad:
        bad += _journey_problems(doc, tc, transit)
        out.append(("NOTE", _stays(doc)))
    for name, budget in ((SPANS, SPANS_BUDGET), (TRIPS, TRIPS_BUDGET)):
        size = _gz(web_dir / name)
        if size > budget:
            bad.append(f"{name} is {size / 1e3:.0f} kB gzipped, over {budget / 1e3:.0f} kB")
        else:
            out.append(("NOTE", f"{name}: {size / 1e3:.0f} kB gzipped"))
    if bad or any(lv == "FAIL" for lv, _ in out):
        return out + [("FAIL", "; ".join(bad))] if bad else out
    return out + [("PASS", f"{SPANS} and {TRIPS}: one span per station, {n} areas as tren_coche.json, every journey "
                           f"from {clock(DAY_START)} on, none of the day's (before 24:00) shorter than its "
                           f"shortest to or from Madrid, none faster than {T.FASTEST_KMH} km/h")]

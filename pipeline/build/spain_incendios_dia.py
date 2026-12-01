"""incendios_dia.json: Spain's big wildfires day by day, as the VIIRS satellites saw them, for the lens and panel of
web/js/ext/incendios (DECISIONS E278-E281, A95, F115-F116).

* **Fires** (E279): every EFFIS perimeter of the seasons in effis.YEARS with AREA_HA ≥ MIN_HA (our convention) and at
  least one VIIRS detection in its window. One above the threshold with none goes to `unseen`. The name is EFFIS's own
  commune and province.
* **Detections** (E278): a NASA FIRMS type-0 detection (Suomi NPP, NOAA-20) belongs to a fire when the centre of its
  pixel lies inside the fire's final EFFIS perimeter (even-odd rule on the lon/lat rings, so holes are out) and its
  local day lies in [FIREDATE - WINDOW_DAYS, FINALDATE + WINDOW_DAYS]. Local days are Europe/Madrid, or Atlantic/Canary
  for a perimeter south of CANARY_LAT (the geometry decides, since EFFIS writes the province as «Tenerife»).
* **Passes**: one satellite's detections less than PASS_GAP_MIN minutes apart. A pass's points are stored together,
  in time order, so the browser takes the next `n` points for each pass.
* **EFFIS's end** (F116): an end that is the start plus a whole number of days to the minute, with a start time other
  than 00:00, is not shown as the fire's end (`effis_end_days` says how many days); the window still uses it.
* **Days**: every local date from the first day with a detection to the last; day 1 is the first.
* **Map**: points and rings in map km (the Canaries in their inset); a point the inset box hides is dropped and
  counted. Rings drop vertices closer than SIMPLIFY_KM. Each land hex with a point records the first day and the count.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ..core.fetch import read_manifest
from ..core.geo import Shape
from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es import firms as FIRMS
from ..sources.es.effis import YEARS
from .texts_es import date_text, vintage
from .world import simplify

FIRMS_ID, EFFIS_ID = "nasa_firms_viirs", "effis_incendios"
REQUIRES = ["_world", EFFIS_ID, FIRMS_ID]
FILE = "incendios_dia.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
MIN_HA = 10000  # E279: a convention, said to be one
WINDOW_DAYS = 1  # E278: local days before EFFIS's start and after its end that still count
PASS_GAP_MIN = 15  # one satellite's detections closer than this are one pass
SIMPLIFY_KM = 0.1  # ring vertices closer than this are dropped
CANARY_LAT = 30.0  # a perimeter wholly south of this is in the Canaries
MADRID, CANARY = ZoneInfo("Europe/Madrid"), ZoneInfo("Atlantic/Canary")
ANCHOR = ("203513", 1000, "2022-06-17")  # check(): Sierra de la Culebra, its points and busiest day
FIRES_RANGE = (10, 60)
BIG_BYTES = 2_000_000


def rules(retrieved: str) -> dict:
    return {
        "point": tr(
            "Cada cuadrado es el centro de un píxel de unos 375 m en el que el satélite vio fuego activo al pasar: un "
            "foco de calor, no el frente del incendio ni la superficie quemada. Nubes y humo espeso ocultan fuego, y "
            "entre pasada y pasada hay horas (dos satélites, de noche hacia las 3-5 h y de tarde hacia las 14-16 h, "
            "hora peninsular). Un día sin focos no quiere decir que el fuego estuviera apagado.",
            "Each square is the centre of a pixel of about 375 m in which the satellite saw active fire as it passed: "
            "a hot spot, not the fire front or the burnt area. Clouds and thick smoke hide fire, and passes are hours "
            "apart (two satellites, at night around 3-5 am and in the afternoon around 2-4 pm, mainland time). A day "
            "without detections does not mean the fire was out."),
        "perimeter": tr(
            "Un foco cuenta para un incendio si el centro de su píxel cae dentro del perímetro final que cartografió el "
            "EFFIS; los huecos del perímetro no cuentan. Un píxel que ardía en el borde pero cuyo centro queda fuera "
            "no sale.",
            "A detection counts for a fire when the centre of its pixel falls inside the final perimeter EFFIS mapped; "
            "holes in the perimeter do not count. A pixel burning at the edge whose centre lies outside is left out."),
        "window": tr(
            "Cuentan los focos desde el día antes de la fecha de inicio del EFFIS hasta el día después de su fecha de "
            "fin. Ese margen de un día es una convención nuestra: el EFFIS no dice en qué huso da sus fechas.",
            "Detections count from the day before EFFIS's start date to the day after its end date. That one-day "
            "margin is our convention: EFFIS does not say which time zone its dates are in."),
        "days": tr(
            "Los días son de calendario en hora peninsular (hora canaria en Canarias). El día 1 es el primero con algún "
            "foco, y los días sin focos entre dos que los tienen también cuentan. Cada hexágono toma el día en que el "
            "satélite vio fuego en él por primera vez.",
            "Days are calendar days in mainland time (Canary time in the Canaries). Day 1 is the first with a "
            "detection, and days without detections between two that have them count too. Each hex takes the day the "
            "satellite first saw fire in it."),
        "passes": tr(
            "Una pasada son los focos de un mismo satélite separados menos de {gap} minutos. Vuelan Suomi NPP (desde "
            "2016) y NOAA-20 (desde 2018), así que en 2016 y 2017 hay la mitad de pasadas. La potencia radiativa (FRP, "
            "en MW) se suma por pasada, porque es la de un instante; no se suma a lo largo del día.",
            "A pass is one satellite's detections less than {gap} minutes apart. Suomi NPP (from 2016) and NOAA-20 "
            "(from 2018) fly, so 2016 and 2017 have half the passes. Fire radiative power (FRP, in MW) is added up per "
            "pass, because it is the power at one instant; it is never added up over a day.").format(gap=PASS_GAP_MIN),
        "select": tr(
            "Salen todos los perímetros del EFFIS de {first} a {last} de {ha} ha o más con algún foco; ese umbral es "
            "una convención nuestra. El nombre es el municipio y la provincia que da el EFFIS.",
            "Every EFFIS perimeter of {first} to {last} of {ha} ha or more with at least one detection is listed; that "
            "threshold is our convention. The name is the municipality and province EFFIS gives.").format(
            first=str(YEARS[0]), last=str(YEARS[-1]), ha=MIN_HA),
        "end": tr(
            "En algunos incendios la fecha de fin del EFFIS es la de inicio más un número exacto de días, al minuto "
            "(Tábara 2022: del 17-07 a las 21:23 al 24-07 a las 21:23). El EFFIS no explica esas fechas y no parecen el "
            "fin observado, así que en esos incendios no se da fin; la ventana de focos sí la usa.",
            "In some fires EFFIS's end date is the start plus an exact number of days, to the minute (Tábara 2022: "
            "17-07 at 21:23 to 24-07 at 21:23). EFFIS does not explain those dates and they do not look like an "
            "observed end, so those fires show no end; the window of detections still uses it."),
        "merge": tr(
            "Un perímetro del EFFIS puede juntar varios incendios que acabaron uniéndose; sus focos son entonces los "
            "de todos ellos.",
            "An EFFIS perimeter can join several fires that merged; its detections are then those of all of them."),
        "credit": tr(
            "Fuentes: NASA FIRMS (VIIRS 375 m de Suomi NPP y NOAA-20, procesamiento estándar), descargado el {day}, y "
            "perímetros del EFFIS (Copernicus, CC BY 4.0). Elaboración propia. ",
            "Sources: NASA FIRMS (VIIRS 375 m from Suomi NPP and NOAA-20, standard processing), downloaded on {day}, "
            "and EFFIS perimeters (Copernicus, CC BY 4.0). Our own work. ").format(
            day=date_text(date.fromisoformat(retrieved)) if retrieved else "") + FIRMS.ACKNOWLEDGEMENT,
    }


def selected(effis: list[dict]) -> list[dict]:
    """The perimeters at or above MIN_HA, largest first (ties by id)."""
    return sorted((f for f in effis if f["area_ha"] >= MIN_HA), key=lambda f: (-f["area_ha"], str(f["id"])))


def fire_name(f: dict) -> str:
    """EFFIS's commune (province), as EFFIS writes them."""
    c, p = f.get("commune"), f.get("province")
    return f"{c} ({p})" if c and p else c or p or str(f["id"])


def zone_of(rings: list) -> ZoneInfo:
    """Atlantic/Canary for a perimeter wholly south of CANARY_LAT, else Europe/Madrid."""
    return CANARY if max(lat for r in rings for _, lat in r) < CANARY_LAT else MADRID


def window(f: dict) -> tuple[date, date]:
    """[EFFIS start − WINDOW_DAYS, end + WINDOW_DAYS], local dates."""
    if not f.get("start") or not f.get("end"):
        raise ValueError(f"EFFIS perimeter {f['id']} has no start or end date")
    d = timedelta(days=WINDOW_DAYS)
    return date.fromisoformat(f["start"][:10]) - d, date.fromisoformat(f["end"][:10]) + d


def fixed_end(f: dict) -> int | None:
    """The days of an EFFIS end that is the start plus a whole number of days to the minute (17-07 21:23 → 24-07
    21:23), or None. A date-only start ("… 00:00", as in 2016-2017) cannot tell such an end from an observed one."""
    a, b = datetime.fromisoformat(f["start"]), datetime.fromisoformat(f["end"])
    if (a.hour, a.minute) == (0, 0) or b <= a or (b - a) % timedelta(days=1):
        return None
    return (b - a).days


def utc(t: str) -> datetime:
    return datetime.fromisoformat(t).replace(tzinfo=timezone.utc)


def by_year(firms: dict) -> dict[int, list[int]]:
    """Detection indices by UTC year, so a fire only looks at the years its window spans."""
    out: dict[int, list[int]] = {}
    for i, t in enumerate(firms["t"]):
        out.setdefault(int(t[:4]), []).append(i)
    return out


def detections(f: dict, firms: dict, years: dict[int, list[int]]) -> list[tuple[int, datetime]]:
    """[(detection index, local time)] of a fire: inside its perimeter and window, in time order."""
    shape = Shape(f["rings"])
    lo0, la0, lo1, la1 = shape.bbox
    tz = zone_of(f["rings"])
    a, b = window(f)
    out = []
    # Local time is ahead of UTC, so local 1 January can be UTC 31 December of the year before.
    for y in range(a.year - 1, b.year + 1):
        for i in years.get(y, []):
            lon, lat = firms["lon"][i], firms["lat"][i]
            if lon < lo0 or lon > lo1 or lat < la0 or lat > la1:
                continue
            local = utc(firms["t"][i]).astimezone(tz)
            if a <= local.date() <= b and shape.contains(lon, lat):
                out.append((i, local))
    out.sort(key=lambda x: (x[1], x[0]))
    return out


def passes(points: list[tuple[int, datetime]], sats: list[str]) -> list[list[tuple[int, datetime]]]:
    """Group a fire's points into passes: one satellite's consecutive times less than PASS_GAP_MIN apart. Passes come
    in time order, each with its points in time order."""
    by_sat: dict[str, list] = {}
    for p in points:
        by_sat.setdefault(sats[p[0]], []).append(p)
    out = []
    gap = timedelta(minutes=PASS_GAP_MIN)
    for pts in by_sat.values():
        cur = [pts[0]]
        for p in pts[1:]:
            if p[1] - cur[-1][1] < gap:
                cur.append(p)
            else:
                out.append(cur)
                cur = [p]
        out.append(cur)
    out.sort(key=lambda ps: (ps[0][1], sats[ps[0][0]]))
    return out


def day_list(first: date, last: date) -> list[str]:
    return [(first + timedelta(days=k)).isoformat() for k in range((last - first).days + 1)]


def flat_ring(ring: list[tuple[float, float]]) -> list[float]:
    out = []
    for x, y in ring:
        out += [round(x, 1), round(y, 1)]
    return out


def fire_doc(f: dict, groups: list[list[tuple[int, datetime]]], firms: dict, proj, grid: HexGrid,
             owner: list[int]) -> tuple[dict, int]:
    """A fire's entry of the file, and the points the inset box hid."""
    first = min(g[0][1].date() for g in groups)
    last = max(g[0][1].date() for g in groups)
    days = day_list(first, last)
    index = {d: k for k, d in enumerate(days)}
    xs, ys, pass_docs, cells, hidden = [], [], [], {}, 0
    for g in groups:
        k = index[g[0][1].date().isoformat()]
        n, frp = 0, 0.0
        for i, _ in g:
            lon, lat = firms["lon"][i], firms["lat"][i]
            if proj.occluded(lon, lat):
                hidden += 1
                continue
            x, y = proj(lon, lat)
            xs.append(round(x * 10))
            ys.append(round(y * 10))
            n += 1
            frp += firms["frp"][i]
            c = grid.cell_at(x, y)
            if c >= 0 and owner[c] >= 0:
                if c in cells:
                    cells[c][1] += 1
                else:
                    cells[c] = [k, 1]
        if n:
            pass_docs.append({"day": k, "time": g[0][1].strftime("%H:%M"), "sat": firms["sat"][g[0][0]], "n": n,
                              "frp": round(frp, 1)})
    rings = []
    for r in f["rings"]:
        pts = simplify([proj(lon, lat) for lon, lat in r], SIMPLIFY_KM)
        if len(pts) >= 4:
            rings.append(flat_ring(pts))
    all_x = [v for r in rings for v in r[0::2]] or [x / 10 for x in xs]
    all_y = [v for r in rings for v in r[1::2]] or [y / 10 for y in ys]
    tz = zone_of(f["rings"])
    return {
        "id": str(f["id"]), "name": fire_name(f), "commune": f.get("commune"), "province": f.get("province"),
        "area_ha": round(f["area_ha"]), "effis_start": f["start"][:10], "effis_end": f["end"][:10],
        "tz": tz.key, "bbox": [round(min(all_x), 1), round(min(all_y), 1), round(max(all_x), 1), round(max(all_y), 1)],
        **({"effis_end_days": n} if (n := fixed_end(f)) else {}),
        "rings": rings, "days": days, "passes": pass_docs, "x": xs, "y": ys,
        "cells": [[c, k, n] for c, (k, n) in sorted(cells.items())],
    }, hidden


def fires_doc(effis: list[dict], firms: dict, proj, grid: HexGrid, owner: list[int]) -> tuple[list, list, int]:
    """(fires, unseen, hidden by the inset) for the file."""
    years = by_year(firms)
    fires, unseen, hidden, taken = [], [], 0, set()
    for f in selected(effis):
        pts = detections(f, firms, years)
        if not pts:
            unseen.append({"id": str(f["id"]), "name": fire_name(f), "area_ha": round(f["area_ha"]),
                           "year": int(f["start"][:4]) if f.get("start") else f["year"]})
            continue
        mine = {i for i, _ in pts}
        if shared := taken & mine:
            raise ValueError(f"EFFIS {f['id']}: {len(shared)} detections already in another fire")
        taken |= mine
        doc, h = fire_doc(f, passes(pts, firms["sat"]), firms, proj, grid, owner)
        hidden += h
        if doc["x"]:
            fires.append(doc)
        else:
            unseen.append({"id": doc["id"], "name": doc["name"], "area_ha": doc["area_ha"], "year": f["year"]})
    return fires, unseen, hidden


def build() -> None:
    world = load_interim("_world")
    effis = load_interim(EFFIS_ID)
    payload = load_interim_payload(FIRMS_ID)
    firms = payload["data"]
    if nrt := [f for f, vs in firms["versions"].items() if any(v.upper().endswith("NRT") for v in vs)]:
        raise ValueError(f"near-real-time FIRMS files: {nrt}")
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    fires, unseen, hidden = fires_doc(effis["fires"], firms, proj, grid, world["owner"])
    longest = max((len(f["days"]) for f in fires), default=1)
    retrieved = max((m["retrieved"] for m in read_manifest(FIRMS_ID).values()), default="")[:10]
    print(f"    {len(fires)} fires of {MIN_HA} ha or more, {sum(len(f['x']) for f in fires)} detections, "
          f"{len(unseen)} unseen, {hidden} hidden by the inset; longest {longest} days")
    write_web(FILE, {
        "version": VERSION, "vintage": vintage(payload["vintage"]), "sources": [FIRMS_ID, EFFIS_ID],
        "min_ha": MIN_HA, "window_days": WINDOW_DAYS, "domain": [1, max(2, longest)],
        "satellites": FIRMS.SATELLITES, "rules": rules(retrieved), "retrieved": retrieved,
        "fires": fires, "unseen": unseen, "hidden_by_inset": hidden,
    })


def point_keys(fire: dict) -> list[tuple]:
    """Each point of a fire as (day, time, satellite, x, y), to find a detection in two fires."""
    out, j = [], 0
    for p in fire["passes"]:
        for _ in range(p["n"]):
            out.append((fire["days"][p["day"]], p["time"], p["sat"], fire["x"][j], fire["y"][j]))
            j += 1
    return out


def problems(doc: dict, versions: dict | None) -> list[str]:
    """What is wrong with a file (and the FIRMS versions it was built from, when known)."""
    bad = []
    fires = doc.get("fires", [])
    if not FIRES_RANGE[0] <= len(fires) <= FIRES_RANGE[1]:
        bad.append(f"{len(fires)} fires, not {FIRES_RANGE[0]}-{FIRES_RANGE[1]}")
    seen: dict[tuple, str] = {}
    for f in fires:
        if not f["x"] or len(f["x"]) != len(f["y"]):
            bad.append(f"fire {f['id']} has no points or unpaired x/y")
            continue
        if sum(p["n"] for p in f["passes"]) != len(f["x"]):
            bad.append(f"fire {f['id']}: passes hold {sum(p['n'] for p in f['passes'])} points, not {len(f['x'])}")
            continue
        for k in point_keys(f):
            if seen.setdefault(k, f["id"]) != f["id"]:
                bad.append(f"a detection is in fires {seen[k]} and {f['id']}")
                break
    if versions is not None:
        if nrt := sorted(n for n, vs in versions.items() if any(v.upper().endswith("NRT") for v in vs)):
            bad.append(f"near-real-time FIRMS files: {nrt[:3]}")
    longest = max((len(f["days"]) for f in fires), default=1)
    if doc.get("domain") != [1, max(2, longest)]:
        bad.append(f"domain {doc.get('domain')} is not [1, {max(2, longest)}]")
    fid, least, busiest = ANCHOR
    anchor = next((f for f in fires if f["id"] == fid), None)
    if anchor is None:
        bad.append(f"the anchor fire {fid} is missing")
    else:
        per_day = Counter()
        for p in anchor["passes"]:
            per_day[anchor["days"][p["day"]]] += p["n"]
        top = max(per_day, key=lambda d: (per_day[d], d)) if per_day else None
        if len(anchor["x"]) < least or top != busiest:
            bad.append(f"fire {fid}: {len(anchor['x'])} points, busiest day {top} (expected ≥ {least}, {busiest})")
    return bad


def check(web_dir) -> list[tuple[str, str]]:
    """The fire count, every fire with points, no detection in two fires, no near-real-time file, the anchor fire,
    the domain, the English overlay. NOTEs for EFFIS ends that are the start plus whole days, unseen fires, points under the inset and a file over BIG_BYTES."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the wildfires day-by-day lens is off)")] if is_es else []
    doc = json.loads(path.read_text())
    out = []
    try:
        versions = load_interim(FIRMS_ID)["versions"]
    except FileNotFoundError:
        versions = None
        out.append(("NOTE", f"{FILE}: no {FIRMS_ID} interim; FIRMS versions not checked"))
    bad = problems(doc, versions)
    if not (web_dir / FILE.replace(".json", ".en.json")).exists():
        bad.append("no English overlay")
    fixed = [f"{f['id']} {f['name']} (+{f['effis_end_days']} d)" for f in doc.get("fires", []) if f.get("effis_end_days")]
    if fixed:
        out.append(("NOTE", f"{FILE}: EFFIS end = start + whole days, not shown as the end: {', '.join(fixed)}"))
    for u in doc.get("unseen", []):
        out.append(("NOTE", f"{FILE}: EFFIS {u['id']} {u['name']} ({u['area_ha']} ha) has no VIIRS detection"))
    if doc.get("hidden_by_inset"):
        out.append(("NOTE", f"{FILE}: {doc['hidden_by_inset']} detections hidden by the Canary inset"))
    if (size := path.stat().st_size) > BIG_BYTES:
        out.append(("NOTE", f"{FILE}: {size / 1e6:.1f} MB"))
    if bad:
        return out + [("FAIL", f"{FILE}: " + "; ".join(bad[:8]))]
    n = sum(len(f["x"]) for f in doc["fires"])
    return out + [("PASS", f"{FILE}: {len(doc['fires'])} fires, {n} detections, longest {doc['domain'][1]} days, "
                           f"no detection in two fires, anchor {ANCHOR[0]} busiest on {ANCHOR[2]}")]

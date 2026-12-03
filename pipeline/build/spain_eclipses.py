"""eclipses.json: the solar eclipses of 12 August 2026, 2 August 2027 and 26 January 2028 at every land hex, for the
lens «Eclipses de Sol» (web/js/ext/eclipses; DECISIONS A170, A171, E453-E456, F168).

* **The calculation** (A170): besselian.local at each land hex's centre (its real lon/lat, the Canaries through their
  inset) at sea level, from NASA's elements (nasa_eclipses). Per hex, in UTC seconds from 00:00 of the eclipse's date:
  the contacts, the maximum, the sunset when the Sun sets during the eclipse, the visible maximum and the share of the
  Sun covered then (‰), the magnitude (×1000), the Sun's altitude at the maximum and the central seconds with the Sun
  up. The elements go into the file too, so the tests can work out any place without data/raw.
* **Spain's figures**: the first contact and the last moment any hex still sees the eclipse, the central window, the
  hexes in the central path, the longest central phase and its municipality (the one the map names the hex after), the
  least covered hex. The headline gives one rounded figure (game_copy.rounded, A128/A129); the fold the exact ones.
* **The check against IGN** (E456): the same calculation at each of the 8,131 municipal capitals of SIANE, against the
  table IGN publishes for that municipality (ign_eclipses): the median and the 95th percentile of the differences in
  the contacts and in the central duration, and the municipalities where one says central and the other not. Such a
  disagreement must lie within LIMIT_KM of the path's limit (besselian.edge_km: the limit as the same elements draw
  it; tests/test_besselian.py holds that limit to NASA's path table) or have its central phase within SUNSET_S of the
  sunset; the build records the farthest one so check() can hold it.
"""

from __future__ import annotations

import gzip
import json
import math
import statistics
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Num, and_list, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.ign_eclipses import CITATION as IGN_CITATION
from ..sources.es.provinces import PROVINCES, display_name
from . import besselian as B
from .game_copy import rounded
from .texts_es import vintage

REQUIRES = ["_world", "siane", "nasa_eclipses", "ign_eclipses"]
FILE = "eclipses.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)
VERSION = 1
CONTACTS = ("c1", "c2", "c3", "c4")
LIMIT_KM = 12  # a central/not-central disagreement with IGN this close to the path's limit is the path's edge
SUNSET_S = 120  # ... or this close to the sunset
# check()
GZIP_BUDGET = 90_000
CEUTA = "51"  # province code
CEUTA_2027_S = (280, 300)  # the Ceuta hex's totality in 2027
CONTACT_MEDIAN_S = 8
CONTACT_P95_S = 15
DISAGREE_SHARE = 0.015  # of the municipalities compared
# How far past NASA's fit a contact may lie: the Canaries' last contact in 2028 comes 9.5 min after it (18:00 TDT), and
# there the 88 municipalities' C4 still agree with IGN's within 6 s, as the rest of Spain's.
PAST_FIT_S = 600
ECLIPSE_IDS = ("2026-08-12", "2027-08-02", "2028-01-26")
TIMES = ("c1", "c2", "max", "c3", "c4", "set")  # UTC seconds from 00:00 of the date
ARRAYS = TIMES + ("obs", "alt")
CENTRAL_NOUN = {"total": tr("totalidad", "totality"), "annular": tr("anillo", "annularity")}
MAX_PROVINCES_LISTED = 8  # the fold names the provinces the path crosses up to this many, else counts them


def circumstances(e: dict, points: list[tuple[float, float]]) -> dict[str, list]:
    """besselian.local at each (lon, lat): the contacts, maximum and sunset (whole UTC seconds), the share of the Sun
    covered at the visible maximum (‰) and the Sun's altitude at the maximum (whole degrees). A point the eclipse
    misses, where the Sun is down for all of it or rises during it, raises: every hex of Spain sees all three, in
    the morning or the evening."""
    out: dict[str, list] = {k: [] for k in ARRAYS}
    for lon, lat in points:
        o = B.local(e, lat, lon)
        if o is None or not o["up"]:
            raise ValueError(f"eclipse {e['id']}: not seen at {lon:.3f}, {lat:.3f}")
        if o["rise"] is not None:
            raise ValueError(f"eclipse {e['id']}: sunrise during the eclipse at {lon:.3f}, {lat:.3f}")
        for k in TIMES:
            out[k].append(None if o[k] is None else round(o[k]))
        # A partial eclipse is never said to cover the whole Sun: 99.96 % is 999 ‰, not 1000.
        obs = o["vobs"] * 1000
        out["obs"].append(round(obs) if o["dur"] > 0 else min(999, math.floor(obs)))
        out["alt"].append(round(o["alt"]))
    return out


def durations(a: dict) -> list[int]:
    """The central seconds with the Sun up at each hex: C2 to C3, or to the sunset; 0 outside the central path.
    web/js/ext/eclipses/model.js works it out the same way."""
    return [0 if c2 is None else max(0, (c3 if s is None else min(c3, s)) - c2)
            for c2, c3, s in zip(a["c2"], a["c3"], a["set"])]


# The file's encoding (docs/DATA_CONTRACTS.md): the times as offsets from the maximum (c1: max − C1, c2: max − C2,
# c3: C3 − max, c4: C4 − max), then every column delta-coded along the cells, each value the difference from the
# previous non-null one of its column; a null stays null. Neighbouring hexes have close values, so gzip takes the
# three eclipses from about 115 kB to 45.
OFFSETS = {"c1": -1, "c2": -1, "c3": 1, "c4": 1}


def delta(values: list) -> list:
    out, prev = [], 0
    for v in values:
        out.append(None if v is None else v - prev)
        prev = prev if v is None else v
    return out


def undelta(values: list) -> list:
    out, prev = [], 0
    for v in values:
        if v is not None:
            prev += v
        out.append(None if v is None else prev)
    return out


def encode(a: dict) -> dict[str, list]:
    cols = {k: [None if v is None else OFFSETS[k] * (v - m) for v, m in zip(a[k], a["max"])] if k in OFFSETS else a[k]
            for k in ARRAYS}
    return {k: delta(v) for k, v in cols.items()}


def decode(e: dict) -> dict[str, list]:
    """An eclipse of the file → its absolute columns (UTC seconds, ‰, degrees), as circumstances() made them."""
    cols = {k: undelta(e[k]) for k in ARRAYS}
    return {k: [None if v is None else m + OFFSETS[k] * v for v, m in zip(cols[k], cols["max"])] if k in OFFSETS
            else cols[k] for k in ARRAYS}


def p95(values: list[float]) -> float:
    a = sorted(abs(v) for v in values)
    return a[min(len(a) - 1, int(0.95 * len(a)))]


def compare(e: dict, munis: list[dict], ign: dict[str, dict]) -> dict:
    """The calculation against IGN's table at the municipal capitals: contact differences (ours − IGN, seconds, where
    both give a time), central-duration differences, and the municipalities where one is central and the other not,
    with the farthest such one from the path's limit (km, whole) among those not by the sunset."""
    dc, dd, disagree, far = [], [], 0, 0.0
    n = 0
    for m in munis:
        r = ign.get(m["geoid"])
        if r is None:
            continue
        lon, lat = m["centre"]
        o = B.local(e, lat, lon)
        n += 1
        for k in CONTACTS:
            if r[k] is not None and o[k] is not None:
                dc.append(o[k] - r[k])
        ign_central = r["c2"] is not None or r["c3"] is not None
        if r["c2"] is not None and r["c3"] is not None and o["c2"] is not None:
            dd.append(o["dur"] - (r["c3"] - r["c2"]))
        if ign_central != (o["dur"] > 0):
            disagree += 1
            by_sunset = o["set"] is not None and any(
                o[k] is not None and abs(o[k] - o["set"]) <= SUNSET_S for k in ("c2", "c3"))
            if not by_sunset:
                far = max(far, B.edge_km(e, lat, lon))
    return {"municipalities": n, "contact_median_s": round(statistics.median(dc), 1),
            "contact_p95_s": round(p95(dc), 1), "duration_p95_s": round(p95(dd), 1) if dd else None,
            "central_disagree": disagree, "disagree_limit_km": far if math.isinf(far) else round(far)}


def minutes_text(s: float) -> "Text":  # noqa: F821
    """A duration in seconds as one rounded figure of minutes: «casi cinco minutos» / "almost five minutes"."""
    return tr(rounded(s / 60, "es") + " minutos", rounded(s / 60, "en") + " minutes")


def exact_duration(s: int) -> "Text":  # noqa: F821
    """«4 min 49 s» / "4 min 49 s"."""
    return tr("{m} min {s} s", "{m} min {s} s").format(m=s // 60, s=s % 60) if s >= 60 else tr("{s} s", "{s} s").format(s=s)


def summary(e: dict, a: dict, cells: list[int], names: list[str], provinces: list[str]) -> dict:
    """The eclipse's `spain` block: first contact, last moment seen (C4 or sunset), the central window, central hexes,
    the longest central phase and the least covered hex (indices into `cells`)."""
    n = len(cells)
    dur = durations(a)
    ends = [a["c4"][k] if a["set"][k] is None else min(a["c4"][k], a["set"][k]) for k in range(n)]
    central = [k for k in range(n) if dur[k] > 0]
    starts = [a["c2"][k] if a["set"][k] is None else min(a["c2"][k], a["set"][k]) for k in central]
    stops = [a["c3"][k] if a["set"][k] is None else min(a["c3"][k], a["set"][k]) for k in central]
    top = max(central, key=lambda k: (dur[k], -cells[k]))
    low = min(range(n), key=lambda k: (a["obs"][k], cells[k]))
    return {
        "first_c1": min(a["c1"]), "last_c4": max(ends), "first_central": min(starts), "last_central": max(stops),
        "central_hexes": len(central),
        "longest": {"cell": cells[top], "s": dur[top], "place": names[top]},
        "least": {"cell": cells[low], "obs": a["obs"][low], "place": names[low]},
        "min_obs": a["obs"][low],
        "provinces": sorted({provinces[k] for k in central}),
        "sunset_hexes": sum(1 for v in a["set"] if v is not None),
        "sunset_before_max": sum(1 for k in range(n) if a["set"][k] is not None and a["set"][k] < a["max"][k]),
    }


def headline(e: dict, sp: dict) -> "Text":  # noqa: F821
    """One sentence, one rounded figure: where the central phase lasts longest in Spain and about how long."""
    lead = {"total": tr("La totalidad más larga de España, en {place}: {dur}.",
                        "Spain's longest totality, in {place}: {dur}."),
            "annular": tr("El anillo más largo de España, en {place}: {dur}.",
                          "Spain's longest ring of fire, in {place}: {dur}.")}[e["kind"]]
    return lead.format(place=sp["longest"]["place"], dur=minutes_text(sp["longest"]["s"]))


def fold(e: dict, sp: dict, checked: dict, ign_dur: int | None) -> list:
    """The exact figures under the headline."""
    lines = []
    first = tr("{dur} de {phase} en el centro del hexágono de {place}",
               "{dur} of {phase} at the centre of the {place} hex").format(
        dur=exact_duration(sp["longest"]["s"]), phase=CENTRAL_NOUN[e["kind"]], place=sp["longest"]["place"])
    if ign_dur is not None:
        first = first + tr("; la tabla del IGN da {dur} en su ayuntamiento",
                           "; IGN's table gives {dur} at its town hall").format(dur=exact_duration(ign_dur))
    lines.append(first + ".")
    if len(sp["provinces"]) <= MAX_PROVINCES_LISTED:
        where = and_list([display_name(PROVINCES[p][1]) for p in sp["provinces"]])
    else:
        where = tr("{n} provincias", "{n} provinces").format(n=len(sp["provinces"]))
    lines.append(tr("La franja central cubre {n} hexágonos de {where}.",
                    "The central path covers {n} hexes of {where}.").format(n=sp["central_hexes"], where=where))
    lines.append(tr("Donde menos, en {place}, el Sol queda tapado un {pct} %.",
                    "Where least, in {place}, {pct}% of the Sun is covered.").format(
        place=sp["least"]["place"], pct=Num(sp["min_obs"] / 10, 1)))
    if sp["sunset_before_max"]:
        lines.append(tr("En {n} hexágonos el Sol se pone antes de que acabe; en {m}, antes del máximo.",
                        "In {n} hexes the Sun sets before it ends; in {m}, before the maximum.").format(
            n=sp["sunset_hexes"], m=sp["sunset_before_max"]))
    elif sp["sunset_hexes"]:
        lines.append(tr("En {n} hexágonos el Sol se pone antes de que acabe.",
                        "In {n} hexes the Sun sets before it ends.").format(n=sp["sunset_hexes"]))
    median = checked["contact_median_s"]
    lines.append(tr(
        "Contra la tabla del IGN en {n} municipios, los contactos del mapa van {median} s {side} en la mediana y "
        "difieren menos de {p95} s en el 95 %; la duración central, menos de {dp95} s en el 95 %.",
        "Against IGN's table in {n} municipalities, the map's contacts come {median} s {side} at the median and "
        "differ by less than {p95} s in 95% of them; the central duration, by less than {dp95} s in 95%.").format(
        n=checked["municipalities"], median=Num(abs(median), 1),
        side=tr("antes", "earlier") if median < 0 else tr("después", "later"),
        p95=Num(checked["contact_p95_s"], 1), dp95=Num(checked["duration_p95_s"], 1)))
    if checked["central_disagree"]:
        lines.append(tr("En {k} municipios uno la da por central y el otro no, siempre en el borde de la franja o "
                        "con el Sol poniéndose.",
                        "In {k} municipalities one says central and the other does not, always at the edge of the "
                        "path or with the Sun setting.").format(k=checked["central_disagree"]))
    return lines


def note(sp: dict) -> "Text":  # noqa: F821
    """The eclipse's caveats for the lens card (the browser puts what the colours measure first): the sunset's, only
    when the Sun sets during it somewhere in Spain."""
    out = tr("Horas calculadas, no observadas, y las nubes no son un dato.",
             "Times are worked out, not observed, and clouds are not data.")
    if sp["sunset_hexes"]:
        out = out + tr(" Con relieve, desde un monte el Sol se pone unos minutos más tarde; la puesta de cualquier día "
                       "está en «Sol y reloj».",
                       " With terrain, from a hilltop the Sun sets a few minutes later; any day's sunset is in “Sun and "
                       "clock”.")
    return out + tr(" Contraste: la tabla por municipio del IGN (" + IGN_CITATION + ", actualizada en noviembre de 2025).",
                    " Check: IGN's table by municipality (" + IGN_CITATION + ", updated November 2025).")


def build() -> None:
    world = load_interim("_world")
    siane = load_interim_payload("siane")
    nasa = load_interim_payload("nasa_eclipses")
    ign = load_interim_payload("ign_eclipses")
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    owner, county, counties = world["owner"], world["county"], world["counties"]
    munis = siane["data"]["municipalities"]
    muni_name = {m["geoid"]: display_name(m["name"]) for m in munis}
    cells = [c for c in range(grid.size) if owner[c] >= 0]
    points = [proj.inverse(*grid.center(*grid.col_row(c))) for c in cells]
    codes = [counties[county[c]] if county[c] is not None and county[c] >= 0 else None for c in cells]
    names = [muni_name.get(code, "") for code in codes]
    provinces = [code[:2] if code else world["states"][owner[c]] for code, c in zip(codes, cells)]
    out = []
    for e in nasa["data"]["eclipses"]:
        a = circumstances(e, points)
        sp = summary(e, a, cells, names, provinces)
        checked = compare(e, munis, ign["data"]["eclipses"][e["id"]])
        longest_code = codes[cells.index(sp["longest"]["cell"])]
        r = ign["data"]["eclipses"][e["id"]].get(longest_code)
        ign_dur = r["c3"] - r["c2"] if r and r["c2"] is not None and r["c3"] is not None else None
        print(f"    {e['id']}: {sp['central_hexes']} central hexes, longest {sp['longest']['s']} s in "
              f"{sp['longest']['place']}; IGN median {checked['contact_median_s']} s, p95 {checked['contact_p95_s']} s, "
              f"duration p95 {checked['duration_p95_s']} s, {checked['central_disagree']} disagree "
              f"(farthest {checked['disagree_limit_km']} km from a limit)")
        out.append({
            "id": e["id"], "kind": e["kind"], "date": e["id"], "dt_s": e["dt_s"],
            "elements": {k: e[k] for k in ("t0_tdt", "x", "y", "d", "l1", "l2", "mu", "tan_f1", "tan_f2", "valid")},
            **encode(a), "spain": sp, "headline": headline(e, sp), "fold": fold(e, sp, checked, ign_dur), "note": note(sp),
            "checked": checked,
        })
    write_web(FILE, {
        "version": VERSION,
        "vintage": vintage(nasa["vintage"]) + " · " + tr("contraste: IGN/OAN, noviembre de 2025",
                                                         "checked against IGN/OAN, November 2025"),
        "sources": ["nasa_eclipses", "ign_eclipses"],
        "acknowledgement": nasa["data"]["acknowledgement"],
        "ign_citation": IGN_CITATION,
        "cells": cells,
        "eclipses": out,
        "description": tr(
            "Cuánto se tapa el Sol, cuánto dura la totalidad o el anillo y a qué hora, en el centro de cada hexágono y "
            "a nivel del mar, para los eclipses del 12 de agosto de 2026, el 2 de agosto de 2027 y el 26 de enero de "
            "2028. Es una predicción calculada con los elementos besselianos de Fred Espenak (NASA/GSFC). El tooltip da "
            "la hora oficial de cada sitio (peninsular y Baleares, o Canarias); «Hora del máximo» colorea toda España "
            "con el reloj peninsular.",
            "How much of the Sun is covered, how long totality or the ring lasts and when, at the centre of each hex "
            "and at sea level, for the eclipses of 12 August 2026, 2 August 2027 and 26 January 2028. It is a "
            "prediction worked out from Fred Espenak's Besselian elements (NASA/GSFC). The tooltip gives each place's "
            "official clock (peninsular and Balearic, or Canarian); “Time of the maximum” colours the whole of Spain on "
            "the peninsular clock."),
    })


# ------------------------------------------------------------------ check


def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / FILE
    world_path = web_dir / "world.json"
    is_es = world_path.exists() and json.loads(world_path.read_text()).get("country", {}).get("id") == "es"
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the lens «Eclipses de Sol» is off)")] if is_es else []
    doc = json.loads(path.read_text())
    world = json.loads(world_path.read_text())
    owner, states = world["owner"], world["states"]
    cells = doc["cells"]
    n = len(cells)
    bad = []
    if cells != sorted(c for c in range(len(owner)) if owner[c] >= 0):
        bad.append("cells are not the land hexes in order")
    by_id = {e["id"]: e for e in doc["eclipses"]}
    if missing := [i for i in ECLIPSE_IDS if i not in by_id]:
        bad.append(f"eclipses missing: {missing}")
    ceuta = [k for k, c in enumerate(cells) if states[owner[c]].get("fips") == CEUTA]
    durs = {}
    for e in doc["eclipses"]:
        tag = e["id"]
        if any(len(e[k]) != n for k in ARRAYS):
            bad.append(f"{tag}: arrays not one per land hex")
            continue
        a = decode(e)
        if holes := [cells[k] for k in range(n) if a["c1"][k] is None or a["max"][k] is None or a["c4"][k] is None]:
            bad.append(f"{tag}: {len(holes)} land hexes without c1, max or c4: {holes[:6]}")
            continue
        phases = [[v for v in (a[p][k] for p in ("c1", "c2", "max", "c3", "c4")) if v is not None] for k in range(n)]
        if order := [cells[k] for k in range(n) if phases[k] != sorted(phases[k]) or (a["c2"][k] is None) != (a["c3"][k] is None)]:
            bad.append(f"{tag}: contacts out of order in {len(order)} hexes: {order[:6]}")
        el = {**e["elements"], "dt_s": e["dt_s"]}
        lo_s, hi_s = (B.utc(el, h - el["t0_tdt"]) for h in el["valid"])
        # What the map shows ends at C4 or at the sunset (a C4 after the sunset is never drawn).
        ends = [a["c4"][k] if a["set"][k] is None else min(a["c4"][k], a["set"][k]) for k in range(n)]
        if out := [cells[k] for k in range(n) if not lo_s - PAST_FIT_S <= a["c1"][k] <= ends[k] <= hi_s + PAST_FIT_S]:
            bad.append(f"{tag}: {len(out)} hexes seen more than {PAST_FIT_S} s outside NASA's validity window: {out[:6]}")
        if any(not 0 <= v <= 1000 for v in a["obs"]):
            bad.append(f"{tag}: obscuration outside 0-1000 ‰")
        durs[tag] = durations(a)
        c = e["checked"]
        if abs(c["contact_median_s"]) > CONTACT_MEDIAN_S or c["contact_p95_s"] > CONTACT_P95_S:
            bad.append(f"{tag}: contacts against IGN median {c['contact_median_s']} s, p95 {c['contact_p95_s']} s "
                       f"(limits {CONTACT_MEDIAN_S}, {CONTACT_P95_S})")
        if c["central_disagree"] > DISAGREE_SHARE * c["municipalities"]:
            bad.append(f"{tag}: {c['central_disagree']} municipalities central for one and not the other")
        if c["disagree_limit_km"] > LIMIT_KM:
            bad.append(f"{tag}: a central/not-central disagreement {c['disagree_limit_km']} km from the path's limit "
                       f"and not by the sunset")
    total = durs.get("2027-08-02")
    if not ceuta:
        bad.append("no hex of Ceuta")
    elif total:
        lo, hi = CEUTA_2027_S
        ceuta_s = max(total[k] for k in ceuta)
        if not lo <= ceuta_s <= hi:
            bad.append(f"2027: Ceuta's totality {ceuta_s} s, outside {lo}-{hi}")
        if max(total) > ceuta_s:
            bad.append(f"2027: a hex with a longer totality than Ceuta's {ceuta_s} s")
    size = _gz(path)
    if size > GZIP_BUDGET:
        bad.append(f"{size / 1e3:.0f} kB gzipped, over {GZIP_BUDGET / 1e3:.0f} kB")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad[:8]) + (f" (+{len(bad) - 8})" if len(bad) > 8 else ""))]
    longest = ", ".join(f"{e['id']} {e['spain']['longest']['s']} s in {e['spain']['longest']['place']}"
                        for e in doc["eclipses"])
    agree = ", ".join(f"{e['id']} median {e['checked']['contact_median_s']} s / p95 {e['checked']['contact_p95_s']} s"
                      for e in doc["eclipses"])
    return [("PASS", f"{FILE}: {len(doc['eclipses'])} eclipses at {n} land hexes; longest central phase {longest}; "
                     f"against IGN {agree}; {size / 1e3:.0f} kB gzipped")]

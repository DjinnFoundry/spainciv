"""vuelta.json and vuelta_padron.json: what the card «Desde tu última visita» (web/js/ext/vuelta) needs beyond the
files the lenses already have (DECISIONS A138, E389-E392, F152).

* **vintages**: the latest week of embalses.json, the last day of the AEMET archive in avisos.json and the Padrón year
  of nation.json. The browser stores the three it saw and compares them with these; nothing else is stored.
* **avisos**: for each land zone, in avisos.json's zone order, the days of the last DAYS days (to the archive's end)
  with an orange or red warning in force, and those with a red one, as offsets back from `end` (0 is `end`). A day is
  counted by `spain_avisos.group_days` over every phenomenon, the group «todos» of avisos.json, so the two files cannot
  count differently. Coastal zones are null: «todos» counts land zones only (E240). `spain` is the union over the land
  zones.
  `gaps` are avisos.json's archive gaps that overlap the window: the card says so when one falls after the visitor's
  baseline, so an outage does not read as days without warnings.
* **padron**: the year and the one before it, and Spain's residents in both. vuelta_padron.json carries the residents
  of each municipality of world.counties in the latest year and the change from the year before (null where INE has no
  figure for one of them), and the same pair for each province of world.states, the fallback for a new municipality.
* **cell** (in vuelta_padron.json): each municipality's hex, the one holding its main town (SIANE's capital point),
  moved onto the nearest land hex of its province when that hex is sea, as the population lens places a municipality
  smaller than a hex (`lenses.centre_cell`). The card takes the basin and the warning zone from it, and a tap on a hex
  offers the municipalities whose hex it is besides the one that owns it: 4311 of the 8132 own no hex.

No build date and no text: a rebuild from the cache gives the same bytes, and the overlays vuelta.en.json and
vuelta_padron.en.json are empty.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_web, write_web
from ..countries import active
from .lenses import centre_cell
from .spain_avisos import group_days

COUNTRIES = ("es",)
REQUIRES = ["_world", "siane", "aemet_avisos", "ine_padron", "world.json", "nation.json", "embalses.json", "avisos.json"]
FILE, PADRON_FILE = "vuelta.json", "vuelta_padron.json"
PRODUCES = [FILE, PADRON_FILE]

VERSION = 1
DAYS = 366  # the warnings window: a year back from the archive's end, both ends included


def avisos_end(doc: dict) -> str:
    """The last day avisos.json counts: the end of its last year when that year is partial, else 31 December."""
    last = str(doc["years"][-1])
    return doc["partial"].get(last, [None, f"{last}-12-31"])[1]


def window(o: set[int], r: set[int], end: date, days: int = DAYS) -> dict:
    """{o, r}: the ordinals of `o` and `r` within the `days` days ending on `end`, as offsets back from it, ascending."""
    e = end.toordinal()
    pick = lambda ds: sorted(e - d for d in ds if 0 <= e - d < days)
    return {"o": pick(o), "r": pick(r)}


def avisos_window(src: dict, doc: dict) -> dict:
    """The warnings block of vuelta.json from the interim and avisos.json (whose zone order it follows)."""
    end = date.fromisoformat(avisos_end(doc))
    zones, any_o, any_r = [], set(), set()
    for z in doc["zones"]:
        if z["coastal"]:
            zones.append(None)
            continue
        o, r = group_days(src["days"], z["code"], None)
        zones.append(window(o, r, end))
        any_o |= o
        any_r |= r
    first = date.fromordinal(end.toordinal() - DAYS + 1).isoformat()
    gaps = [[g["from"][:10], g["to"][:10]] for g in doc.get("gaps", []) if g["to"][:10] >= first and g["from"][:10] <= end.isoformat()]
    return {"end": end.isoformat(), "days": DAYS, "zones": zones, "spain": window(any_o, any_r, end), "gaps": gaps}


def padron_files(src: dict, world: dict) -> tuple[dict, dict]:
    """vuelta.json's padron block and vuelta_padron.json."""
    y = src["year"]
    now_k, before_k = str(y), str(y - 1)

    def pair(pop: dict | None) -> tuple[int | None, int | None]:
        a, b = (pop or {}).get(now_k), (pop or {}).get(before_k)
        return a, (a - b if a is not None and b is not None else None)

    munis = [pair(src["municipalities"].get(c["geoid"], {}).get("pop")) for c in world["counties"]]
    provinces = [pair(src["provinces"].get(s["fips"], {}).get("pop")) for s in world["states"]]
    block = {"year": y, "previous": y - 1, "spain": [src["nation"][now_k], src["nation"][before_k]]}
    detail = {"year": y, "previous": y - 1, "now": [a for a, _ in munis], "change": [d for _, d in munis],
              "states": [[a, d] if a is not None else None for a, d in provinces]}
    return block, detail


def home_cells(world_interim: dict, lau: dict) -> list[int]:
    """Each municipality's hex (see the module doc), aligned with the interim's counties; -1 for one SIANE does not
    place."""
    proj, grid = active().world_projection(world_interim), HexGrid(**world_interim["grid"])
    owner, samples = world_interim["owner"], world_interim["county_samples"]
    region = {fips: i for i, fips in enumerate(world_interim["states"])}
    centre = {m["geoid"]: m["centre"] for m in lau["municipalities"]}
    return [centre_cell(grid, owner, samples, *proj(*centre[g]), region.get(g[:2], -1))[0] if g in centre else -1
            for g in world_interim["counties"]]


def build() -> None:
    world = load_web("world.json")
    embalses, avisos, nation = load_web("embalses.json"), load_web("avisos.json"), load_web("nation.json")
    padron = load_interim("ine_padron")
    if nation["year"] != padron["year"]:
        raise ValueError(f"nation.json is of the Padrón {nation['year']}, ine_padron of {padron['year']}")
    block, detail = padron_files(padron, world)
    wi = load_interim("_world")
    if wi["counties"] != [c["geoid"] for c in world["counties"]]:
        raise ValueError("_world and world.json list different municipalities")
    detail["cell"] = home_cells(wi, load_interim("siane"))
    warn = avisos_window(load_interim("aemet_avisos"), avisos)
    write_web(FILE, {
        "version": VERSION,
        "vintages": {"embalses": embalses["vintage"], "avisos": warn["end"], "padron": padron["year"]},
        "avisos": warn, "padron": block,
    })
    write_web(PADRON_FILE, detail)
    print(f"    {sum(len(z['o']) for z in warn['zones'] if z)} zone-days in the {DAYS} days to {warn['end']}; "
          f"Padrón {padron['year'] - 1}–{padron['year']} for {sum(v is not None for v in detail['change'])} of "
          f"{len(detail['change'])} municipalities; {sum(c >= 0 for c in detail['cell'])} placed on a hex")


# --- check ------------------------------------------------------------------------------------------------------

def _offsets_ok(w, days: int) -> str | None:
    """Why a {o, r} block is broken, or None."""
    if not isinstance(w, dict) or not isinstance(w.get("o"), list) or not isinstance(w.get("r"), list):
        return "not {o, r}"
    for lv in "or":
        v = w[lv]
        if any(not isinstance(x, int) or not 0 <= x < days for x in v):
            return f"{lv} offsets outside 0..{days - 1}"
        if v != sorted(set(v)):
            return f"{lv} offsets not ascending"
    if not set(w["r"]) <= set(w["o"]):
        return "red days outside orange-or-red"
    return None


def check(web_dir) -> list[tuple[str, str]]:
    """vuelta.json against the files it follows: its vintages are those of embalses.json, avisos.json and nation.json;
    one zone per avisos.json zone, null for the coastal ones; offsets in range, ascending, red within orange-or-red;
    each land zone's days of the current year, and Spain's, equal avisos.json's «todos» counts when the window holds the
    whole year so far; the gaps are avisos.json's that overlap the window; vuelta_padron.json one value per
    municipality, summing to Spain's residents in vuelta.json and nation.json, and a land hex for each municipality.
    NOTE without the files."""
    web_dir = Path(web_dir)
    path, ppath = web_dir / FILE, web_dir / PADRON_FILE
    if not path.exists() or not ppath.exists():
        return [("NOTE", f"{FILE}: not built (Spain only; the card «Desde tu última visita» is off)")]
    read = lambda name: json.loads((web_dir / name).read_text(encoding="utf-8"))
    doc, detail = read(FILE), read(PADRON_FILE)
    embalses, avisos, nation, world = read("embalses.json"), read("avisos.json"), read("nation.json"), read("world.json")
    bad: list[str] = []
    v = doc.get("vintages", {})
    want = {"embalses": embalses["vintage"], "avisos": avisos_end(avisos), "padron": nation["year"]}
    if off := [f"{k} {v.get(k)!r} ≠ {w!r}" for k, w in want.items() if v.get(k) != w]:
        bad.append("vintages: " + ", ".join(off))
    warn = doc["avisos"]
    days, end = warn["days"], date.fromisoformat(warn["end"])
    if warn["end"] != v.get("avisos"):
        bad.append(f"avisos end {warn['end']} is not the avisos vintage")
    zones = warn["zones"]
    if len(zones) != len(avisos["zones"]):
        bad.append(f"{len(zones)} zones, avisos.json has {len(avisos['zones'])}")
    else:
        jan1 = date(end.year, 1, 1)
        whole_year = (end - jan1).days < days
        counts = avisos["counts"]["todos"].get(str(end.year))
        for k, (z, ref) in enumerate(zip(zones, avisos["zones"])):
            if ref["coastal"]:
                if z is not None:
                    bad.append(f"coastal zone {ref['code']} has days")
                continue
            if why := _offsets_ok(z, days):
                bad.append(f"zone {ref['code']}: {why}")
                continue
            if whole_year and counts is not None:
                last = (end - jan1).days
                got = [sum(1 for x in z[lv] if x <= last) for lv in "or"]
                if got != counts[k]:
                    bad.append(f"zone {ref['code']}: {got} days in {end.year}, avisos.json {counts[k]}")
    if why := _offsets_ok(warn.get("spain"), days):
        bad.append(f"spain: {why}")
    else:
        last = (end - date(end.year, 1, 1)).days
        ref = avisos["spain"]["todos"].get(str(end.year))
        got = [sum(1 for x in warn["spain"][lv] if x <= last) for lv in "or"]
        if last < days and ref is not None and got != ref:
            bad.append(f"spain: {got} days in {end.year}, avisos.json {ref}")
    first = (end - timedelta(days=days - 1)).isoformat()
    want_gaps = [[g["from"][:10], g["to"][:10]] for g in avisos.get("gaps", []) if g["to"][:10] >= first and g["from"][:10] <= warn["end"]]
    if warn.get("gaps") != want_gaps:
        bad.append(f"gaps {warn.get('gaps')!r}, avisos.json in the window {want_gaps!r}")
    n = len(world["counties"])
    if len(detail["now"]) != n or len(detail["change"]) != n:
        bad.append(f"vuelta_padron: {len(detail['now'])} / {len(detail['change'])} values for {n} municipalities")
    cells = detail.get("cell", [])
    if len(cells) != n:
        bad.append(f"vuelta_padron: {len(cells)} hexes for {n} municipalities")
    elif off := [world["counties"][k]["geoid"] for k, c in enumerate(cells)
                 if not isinstance(c, int) or not 0 <= c < len(world["owner"]) or world["owner"][c] < 0]:
        bad.append(f"vuelta_padron: {len(off)} municipalities without a land hex ({', '.join(off[:5])})")
    if len(detail.get("states", [])) != len(world["states"]):
        bad.append(f"vuelta_padron: {len(detail.get('states', []))} provinces for {len(world['states'])}")
    total, p = sum(x or 0 for x in detail["now"]), doc["padron"]
    if total != p["spain"][0] or total != nation["nation"]["population"]:
        bad.append(f"Σ municipalities {total}, vuelta.json {p['spain'][0]}, nation.json {nation['nation']['population']}")
    if (detail["year"], p["year"]) != (v.get("padron"), v.get("padron")) or p["previous"] != p["year"] - 1:
        bad.append(f"Padrón years {detail['year']}/{p['year']}/{p['previous']} against the vintage {v.get('padron')}")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad[:8]))]
    land = sum(z is not None for z in zones)
    return [("PASS", f"{FILE}: vintages {v['embalses']}, {v['avisos']}, {v['padron']} match their files; {land} land "
                     f"zones over {days} days, {end.year} as avisos.json counts it; Padrón of {n} municipalities sums "
                     f"to nation.json, each on a land hex")]

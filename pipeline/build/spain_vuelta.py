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
* **zone** and **basin** (in vuelta_padron.json): each municipality's AEMET land warning zone (index into avisos.json's
  zones) and Boletín basin (index into embalses.json's basins), from its main town's point, not from its hex: a hex
  belongs to one zone and one basin, and on a border hex the town often lies in the other polygon (E390). The zone is
  the land zone of the municipality's own province whose polygon holds the point, else the nearest of them (AEMET's
  polygons have two decimals, about a kilometre); the basin is the first Boletín polygon holding the point, else the
  hex's basin (the polygons' coast is simplified); -1 for the islands, Ceuta and Melilla, outside the Boletín.

No build date and no text: a rebuild from the cache gives the same bytes, and the overlays vuelta.en.json and
vuelta_padron.en.json are empty.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from ..core.geo import Shape
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_web, write_web
from ..countries import active
from .lenses import centre_cell
from .spain_avisos import group_days
from .spain_embalses import OFF_BOLETIN, basin_shapes

COUNTRIES = ("es",)
REQUIRES = ["_world", "siane", "aemet_avisos", "boletin_hidrologico", "ine_padron", "world.json", "nation.json", "embalses.json", "avisos.json"]
FILE, PADRON_FILE = "vuelta.json", "vuelta_padron.json"
PRODUCES = [FILE, PADRON_FILE]

VERSION = 1
DAYS = 366  # the warnings window: a year back from the archive's end, both ends included
# An AEMET zone code is 6, the area, the INE province and the zone («750101»: Álava, Cuenca del Nervión), except on the
# islands, where the island takes the province's place: these are the provinces of those island numbers.
ISLAND_PROVINCE = {"53": "07", "54": "07", "55": "07", "90": "35", "91": "35", "92": "35",
                   "93": "38", "94": "38", "95": "38", "96": "38"}


def zone_province(code: str) -> str:
    """The INE province of an AEMET zone code."""
    return ISLAND_PROVINCE.get(code[2:4], code[2:4])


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


def home_zones(geoids: list[str], points: dict, zones: list[dict], polygons: dict) -> list[int]:
    """Each municipality's land zone (index into `zones`, avisos.json's), from its projected main-town point
    (`points`, geoid → (x, y) in map km): the zone of its province whose polygon (`polygons`, code → projected Shape)
    holds the point, else the nearest of them; -1 without a point or a zone in its province."""
    by_province: dict[str, list[int]] = {}
    for k, z in enumerate(zones):
        if not z["coastal"]:
            by_province.setdefault(zone_province(z["code"]), []).append(k)
    out = []
    for g in geoids:
        mine = by_province.get(g[:2], [])
        if g not in points or not mine:
            out.append(-1)
            continue
        x, y = points[g]
        inside = [k for k in mine if polygons[zones[k]["code"]].contains(x, y)]
        out.append(inside[0] if inside else min(mine, key=lambda k: polygons[zones[k]["code"]].distance(x, y)))
    return out


def home_basins(geoids: list[str], points: dict, shapes: list[Shape], cells: list[int], basins: list[dict]) -> list[int]:
    """Each municipality's Boletín basin (index into `basins`, embalses.json's, and `shapes`, their projected polygons in
    the same order): the first polygon holding its main-town point, else the basin of its hex (`cells`); -1 for a
    province outside the Boletín (OFF_BOLETIN) or a point in no basin."""
    of_cell = {c: k for k, b in enumerate(basins) for c in b["cells"]}
    out = []
    for g, cell in zip(geoids, cells):
        if g[:2] in OFF_BOLETIN or g not in points:
            out.append(-1)
            continue
        out.append(next((k for k, s in enumerate(shapes) if s.contains(*points[g])), of_cell.get(cell, -1)))
    return out


def home_areas(wi: dict, lau: dict, avisos: dict, warn_src: dict, embalses: dict, boletin: dict, cells: list[int]) -> tuple[list[int], list[int]]:
    """(zone, basin) of each municipality of the interim's counties (home_zones, home_basins)."""
    proj = active().world_projection(wi)
    points = {m["geoid"]: proj(*m["centre"]) for m in lau["municipalities"]}
    polygons = {z["code"]: Shape([[proj(lon, lat) for lon, lat in ring] for ring in warn_src["zones"][z["code"]]["polygons"]])
                for z in avisos["zones"] if not z["coastal"]}
    if [b["name"] for b in boletin["basins"]] != [b["name"] for b in embalses["basins"]]:
        raise ValueError("boletin_hidrologico and embalses.json list different basins")
    geoids = wi["counties"]
    return (home_zones(geoids, points, avisos["zones"], polygons),
            home_basins(geoids, points, basin_shapes(boletin["basins"], proj), cells, embalses["basins"]))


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
    lau, warn_src = load_interim("siane"), load_interim("aemet_avisos")
    detail["cell"] = home_cells(wi, lau)
    detail["zone"], detail["basin"] = home_areas(wi, lau, avisos, warn_src, embalses, load_interim("boletin_hidrologico"),
                                                 detail["cell"])
    warn = avisos_window(warn_src, avisos)
    write_web(FILE, {
        "version": VERSION,
        "vintages": {"embalses": embalses["vintage"], "avisos": warn["end"], "padron": padron["year"]},
        "avisos": warn, "padron": block,
    })
    write_web(PADRON_FILE, detail)
    print(f"    {sum(len(z['o']) for z in warn['zones'] if z)} zone-days in the {DAYS} days to {warn['end']}; "
          f"Padrón {padron['year'] - 1}–{padron['year']} for {sum(v is not None for v in detail['change'])} of "
          f"{len(detail['change'])} municipalities; {sum(c >= 0 for c in detail['cell'])} placed on a hex, "
          f"{sum(z >= 0 for z in detail['zone'])} in a warning zone, {sum(b >= 0 for b in detail['basin'])} in a basin")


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
    municipality, summing to Spain's residents in vuelta.json and nation.json, a land hex for each municipality, a land
    zone of its own province for each, and a basin for each outside the Boletín's excluded provinces (OFF_BOLETIN) and
    none for those. NOTE without the files."""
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
    zone, basin = detail.get("zone", []), detail.get("basin", [])
    geoids = [c["geoid"] for c in world["counties"]]
    if len(zone) != n or len(basin) != n:
        bad.append(f"vuelta_padron: {len(zone)} zones / {len(basin)} basins for {n} municipalities")
    else:
        zs, bs = avisos["zones"], embalses["basins"]
        if off := [g for g, z in zip(geoids, zone) if not isinstance(z, int) or not 0 <= z < len(zs) or zs[z]["coastal"]
                   or zone_province(zs[z]["code"]) != g[:2]]:
            bad.append(f"vuelta_padron: {len(off)} municipalities without a land zone of their province ({', '.join(off[:5])})")
        if off := [g for g, b in zip(geoids, basin) if not isinstance(b, int) or not -1 <= b < len(bs)
                   or (b < 0) != (g[:2] in OFF_BOLETIN)]:
            bad.append(f"vuelta_padron: {len(off)} municipalities with a wrong basin ({', '.join(off[:5])})")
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
                     f"to nation.json, each on a land hex, in a land zone of its province and, outside the islands, Ceuta and "
                     f"Melilla, in a basin")]

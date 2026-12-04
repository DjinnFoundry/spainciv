"""hermanados.json: the twinnings Wikidata records for each Spanish municipality, for the lens and panel «Hermanados»
(web/js/ext/hermanados; DECISIONS A370, A371, E680-E682, F290).

* **What counts** (E680): one twinning per pair of a municipality and a partner, whichever of the two items records it
  (sources/es/wikidata_hermanamientos.py, which also merges a pact recorded on a city and on its municipality). A
  partner with an INE code is a Spanish municipality, and so is a partner in Spain with no code at all that Wikidata
  calls a settlement or a population entity, in the municipality whose SIANE outline holds its point (a parish); any
  other partner in Spain (a province, an island) is left out and counted, and check() names the count. A pair of two
  Spanish municipalities is one twinning, listed under both. A municipality twinned with itself (a village of it) is
  left out.
* **Where it goes**: each municipality to the hex of its capital (SIANE `centre`, spain_fiesta.municipality_cells); a
  hex's value in the browser is the sum over the municipalities whose capital it holds.
* **Partners abroad**: their country is the group of current countries Wikidata gives them (E681), joined when there
  are several («Francia / Mónaco»), so a place given two countries is counted under both together and under neither
  alone; each group keeps its QIDs, so the panel can show together every group that shares a country. Every partner
  Wikidata places in Western Sahara or in the Sahrawi Republic, alone or with Morocco, counts under one group,
  «Sáhara Occidental» (WESTERN_SAHARA; David's call, E681). Two
  partners of one town left with the same name carry their first-level division («Kansas City (Misuri)»), and a
  partner whose English name is that of a Spanish municipality and the start of its Spanish one keeps the Spanish one
  in English («Cartagena de Indias»). A partner's point is projected without the Canary inset; it is `in_frame` when it falls on the map and
  not under the Canary box. A Canarian town keeps `true_xy`, its point without the inset, from which the browser takes
  the direction of each ray that leaves the map (A371).
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, tr
from ..core.store import load_interim, load_interim_payload, load_web, write_web
from ..countries import active
from .spain_fiesta import locate, municipality_cells
from .texts_es import vintage

COUNTRIES = ("es",)
SOURCE = "wikidata_hermanamientos"
REQUIRES = ["_world", "siane", SOURCE, "world.json"]
FILE = "hermanados"
PRODUCES = [f"{FILE}.json"]
VERSION = 1
SPAIN = "Q29"
# Western Sahara (Q6250) and the Sahrawi Arab Democratic Republic (Q40362): a partner Wikidata gives either of them, with
# or without Morocco, counts under Western Sahara alone, by that name (E681).
WESTERN_SAHARA = "Q6250"
SAHARA = frozenset({WESTERN_SAHARA, "Q40362"})
WESTERN_SAHARA_NAME = tr("Sáhara Occidental", "Western Sahara")
CANARIAS = ("35", "38")
SIZE_LIMIT_KB = 200
# check() anchors that tolerate live edits of Wikidata: thresholds, not counts.
MADRID, MADRID_MIN = "28079", 30
TOTAL_RANGE = (1000, 3000)
FIRST_COUNTRY = "Francia"


def plain(proj, lon: float, lat: float) -> tuple[float, float]:
    """A point on the map with no inset: where a place really lies in the map's plane (km, y down)."""
    base = getattr(proj.base, "base", proj.base)
    x, y = base(lon, lat)
    return x - proj.min_x + proj.margin, proj.max_y - y + proj.margin


def rounded(xy) -> list[float]:
    return [round(xy[0], 1), round(xy[1], 1)]


def place_name(p: dict, spanish: set[str]) -> Text:
    """A partner abroad's name: with its first-level division when it has a namesake among the town's partners; in
    English its longer Spanish name when the English one is a Spanish municipality's and the Spanish one starts with it
    (Cartagena de Indias, not Cartagena; Porto stays Porto)."""
    es, en = p["es"], p["en"]
    if en in spanish and es != en and es.startswith(en + " "):
        en = es
    if r := p.get("region"):
        es, en = f"{es} ({r['es']})", f"{en} ({r['en']})"
    return tr(es, en)


def group_name(qids: list[str], names: dict[str, dict]) -> Text:
    """The name of a group of countries: «Francia / Mónaco», «Sáhara Occidental»; a country without a label keeps its QID, and a
    place with no current country goes under «País sin registrar»."""
    if not qids:
        return tr("País sin registrar", "Country not recorded")
    if list(qids) == [WESTERN_SAHARA]:
        return WESTERN_SAHARA_NAME
    es = " / ".join(sorted(((names.get(q) or {}).get("es") or q for q in qids), key=str.casefold))
    en = " / ".join(sorted(((names.get(q) or {}).get("en") or q for q in qids), key=str.casefold))
    return tr(es, en)


def country_group(qids) -> tuple[str, ...]:
    """A partner's group of countries: its current countries, or Western Sahara alone when one of them is Western Sahara
    or the Sahrawi Republic (E681)."""
    return (WESTERN_SAHARA,) if SAHARA & set(qids) else tuple(qids)


def resolve(src: dict, index: dict[str, int], county_names: list[str], spanish_at) -> tuple[dict, dict]:
    """Each link's two ends: {(k, partner): (place key, start, local_name)} and counts of what was left out.

    A place key is ("es", county, locality name or None) or ("abroad", QID). `spanish_at(lon, lat)` → the county
    index of the municipality holding a point in Spain without an INE code. The locality name is the partner's
    village; `local_name` is the village of municipality k that signed the pact."""
    places = src["places"]
    skipped = {"unknown_code": 0, "unnamed": 0, "itself": 0, "spain_unplaced": 0, "spain_other": 0}
    out: dict = {}

    def local(name: str | None, k: int) -> str | None:
        return None if not name or name == county_names[k] else name

    for link in src["links"]:
        k = index.get(link["ine"])
        if k is None:
            skipped["unknown_code"] += 1
            continue
        p = places.get(link["partner"]) or {}
        ine = p.get("ine") or ""
        if len(ine) in (5, 11) and ine[:5] in index:
            kp = index[ine[:5]]
            key = ("es", kp, local(p.get("es"), kp) if len(ine) == 11 else None)
        elif SPAIN in p.get("countries", []):
            if ine or not p.get("settled"):
                skipped["spain_other"] += 1
                continue
            if not p.get("coord") or (kp := spanish_at(*p["coord"])) is None:
                skipped["spain_unplaced"] += 1
                continue
            key = ("es", kp, local(p.get("es"), kp))
        elif not p.get("es"):
            skipped["unnamed"] += 1
            continue
        else:
            key = ("abroad", link["partner"])
        if key[0] == "es" and key[1] == k:
            skipped["itself"] += 1
            continue
        out[(k, link["partner"])] = (key, link["start"], local(link["local_name"], k))
    return out, skipped


def doc(src: dict, wi: dict, lau: dict, size: tuple[float, float], spanish_at=None) -> tuple[dict, dict]:
    """hermanados.json from the source interim (its `data` plus `vintage`), the `_world` and `siane` interims and the
    map's (width, height); and the counts of what was left out, for the build's line."""
    proj, grid = active().world_projection(wi), HexGrid(**wi["grid"])
    geoids = wi["counties"]
    index = {g: k for k, g in enumerate(geoids)}
    world_names = {m["geoid"]: m["name"] for m in lau["municipalities"]}
    county_names = [world_names.get(g, "") for g in geoids]
    munis = [m for m in lau["municipalities"] if m["geoid"] in index]
    cells = municipality_cells(grid, wi["owner"], proj, munis)
    centre = {m["geoid"]: m["centre"] for m in munis}
    if spanish_at is None:
        def spanish_at(lon, lat):
            codes, _ = locate([[lon, lat]], munis, proj)
            return index.get(codes[0])
    links, skipped = resolve(src, index, county_names, spanish_at)

    # The twinnings by town: Spanish pairs under both towns, once in the count.
    by_town: dict[int, dict] = {}
    spanish_pairs: set[frozenset] = set()

    def add(k, key, start, local_name):
        """One twinning per municipality and partner: the municipality's own item over a village's, the earliest
        start, and the village's name only when every statement of the pair comes from one."""
        target = key[1] if key[0] == "es" else key
        have = by_town.setdefault(k, {}).get(target)
        if not have:
            by_town[k][target] = (key, start, local_name)
            return
        old_key, old_start, old_local = have
        starts = [y for y in (old_start, start) if y]
        by_town[k][target] = (key if key[0] == "es" and key[2] is None else old_key, min(starts) if starts else None,
                              None if old_local is None or local_name is None else old_local)

    for (k, _), (key, start, local_name) in sorted(links.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        add(k, key, start, local_name)
        if key[0] == "es":
            kp = key[1]
            spanish_pairs.add(frozenset((k, kp)))
            add(kp, ("es", k, local_name), start, key[2])

    # Countries: the groups of current countries, most twinnings first.
    places_src, names = src["places"], src["countries"]
    group_of = {q: country_group(p.get("countries") or ()) for q, p in places_src.items()}
    tally: dict[tuple, int] = {}
    for row in by_town.values():
        for key, _, _ in row.values():
            if key[0] == "abroad":
                tally[group_of[key[1]]] = tally.get(group_of[key[1]], 0) + 1
    order = sorted(tally, key=lambda g: (-tally[g], str(group_name(list(g), names)["es"]).casefold()))
    group_index = {g: i for i, g in enumerate(order)}
    countries = [{"name": group_name(list(g), names), "qids": list(g), "twinnings": tally[g]} for g in order]

    # Places: the Spanish ones by county and name, then those abroad by QID.
    keys = sorted({key for row in by_town.values() for key, _, _ in row.values()},
                  key=lambda key: (0, key[1], key[2] or "") if key[0] == "es" else (1, int(key[1][1:])))
    width, height = size
    spanish_names = set(county_names)
    place_list = []
    for key in keys:
        if key[0] == "es":
            g = geoids[key[1]]
            place_list.append({"name": key[2], "county": key[1], "country": -1,
                               "xy": rounded(proj(*centre[g])) if g in centre else None, "in_frame": True})
            continue
        p = places_src[key[1]]
        xy = plain(proj, *p["coord"]) if p.get("coord") else None
        inside = bool(xy) and 0 <= xy[0] <= width and 0 <= xy[1] <= height and not proj.occluded(*p["coord"])
        place_list.append({"name": place_name(p, spanish_names), "county": -1, "country": group_index[group_of[key[1]]],
                           "xy": rounded(xy) if xy else None, "in_frame": inside})
    place_index = {key: i for i, key in enumerate(keys)}

    rows = []
    for k in sorted(by_town):
        g = geoids[k]
        if g not in centre:
            raise ValueError(f"{g}: twinned municipality without a SIANE capital")
        xy = proj(*centre[g])
        true = plain(proj, *centre[g]) if g[:2] in CANARIAS else None
        linked = sorted(([place_index[key], start, local_name] for key, start, local_name in by_town[k].values()),
                        key=lambda x: x[0])
        rows.append([k, cells[g], rounded(xy), rounded(true) if true else None, linked])
    foreign = sum(c["twinnings"] for c in countries)
    out = {
        "version": VERSION, "vintage": vintage(src["vintage"]), "date": src["vintage"].rsplit(" ", 1)[-1],
        "source": SOURCE, "countries": countries, "places": place_list,
        "towns": {"columns": ["county", "cell", "xy", "true_xy", "links"], "rows": rows},
        "spain": {"towns": len(rows), "twinnings": foreign + len(spanish_pairs), "between_spanish": len(spanish_pairs)},
        "left_out": skipped,
    }
    return out, {**src.get("counts", {}), **skipped}


def build() -> None:
    payload = load_interim_payload(SOURCE)
    world = load_web("world.json")
    out, skipped = doc({**payload["data"], "vintage": payload["vintage"]}, load_interim("_world"), load_interim("siane"),
                       (world["width"], world["height"]))
    write_web(f"{FILE}.json", out)
    s = out["spain"]
    top = ", ".join(f"{c['name']['es'] if isinstance(c['name'], Text) else c['name']} {c['twinnings']}"
                    for c in out["countries"][:5])
    print(f"    {FILE}.json: {s['towns']} municipalities, {s['twinnings']} twinnings ({s['between_spanish']} between "
          f"two Spanish municipalities); {top}; left out: {skipped}")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """hermanados.json against world.json and its own sums. Nothing on another country's map; a missing file is a
    NOTE (the source needs a fetch from Wikidata)."""
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json not built (run: fetch {SOURCE} --country es, then build spain_hermanados)")]
    world = json.loads((Path(web_dir) / "world.json").read_text())
    return check_doc(json.loads(path.read_text()), world, path.stat().st_size)


def check_doc(d: dict, world: dict, size: int = 0) -> list[tuple[str, str]]:
    """Counties and cells valid, the Spanish pairs symmetric, the totals the sums of the rows, every Spanish point on
    the map, every place abroad named, and the anchors (Madrid's count, France first, the total)."""
    bad = []
    counties, owner, county_of = world["counties"], world["owner"], world["county"]
    width, height = world["width"], world["height"]
    places, countries = d.get("places", []), d.get("countries", [])
    rows = d.get("towns", {}).get("rows", [])
    town_of = {r[0]: r for r in rows}
    pairs, foreign = set(), 0
    for k, cell, xy, true, links in rows:
        if not 0 <= k < len(counties):
            bad.append(f"county {k} out of range")
            continue
        if not 0 <= cell < len(owner) or owner[cell] < 0:
            bad.append(f"{counties[k]['geoid']}: cell {cell} is not land")
        if not (0 <= xy[0] <= width and 0 <= xy[1] <= height):
            bad.append(f"{counties[k]['geoid']}: point {xy} off the map")
        if (true is not None) != (counties[k]["geoid"][:2] in CANARIAS):
            bad.append(f"{counties[k]['geoid']}: true_xy only for the Canaries")
        if not links:
            bad.append(f"{counties[k]['geoid']}: a town with no twinning")
        seen = set()
        for place, start, _ in links:
            p = places[place] if 0 <= place < len(places) else None
            if p is None:
                bad.append(f"{counties[k]['geoid']}: place {place} out of range")
                continue
            target = ("es", p["county"]) if p["county"] >= 0 else ("abroad", place)
            if target in seen:
                bad.append(f"{counties[k]['geoid']}: twinned twice with {target}")
            seen.add(target)
            if start is not None and not 1000 <= start <= 2100:
                bad.append(f"{counties[k]['geoid']}: start year {start}")
            if p["county"] >= 0:
                other = town_of.get(p["county"])
                if not other or not any(places[q]["county"] == k for q, _, _ in other[4]):
                    bad.append(f"{counties[k]['geoid']} → {counties[p['county']]['geoid']} is not listed back")
                pairs.add(frozenset((k, p["county"])))
            else:
                foreign += 1
    for i, p in enumerate(places):
        if p["county"] < 0:
            if not 0 <= p["country"] < len(countries):
                bad.append(f"place {i}: country {p['country']}")
            if not p["name"]:  # the source gives every place a name in each language, or leaves it out
                bad.append(f"place {i}: no name")
        elif not (p["xy"] and 0 <= p["xy"][0] <= width and 0 <= p["xy"][1] <= height and p["in_frame"]):
            bad.append(f"place {i} ({counties[p['county']]['geoid']}): a Spanish point off the map")
    s = d.get("spain", {})
    if s.get("towns") != len(rows):
        bad.append(f"spain.towns {s.get('towns')}, {len(rows)} rows")
    if s.get("between_spanish") != len(pairs):
        bad.append(f"spain.between_spanish {s.get('between_spanish')}, {len(pairs)} pairs")
    if sum(c["twinnings"] for c in countries) != foreign:
        bad.append(f"the countries add up to {sum(c['twinnings'] for c in countries)}, the rows to {foreign}")
    if s.get("twinnings") != foreign + len(pairs):
        bad.append(f"spain.twinnings {s.get('twinnings')}, the rows {foreign + len(pairs)}")
    if [c["twinnings"] for c in countries] != sorted((c["twinnings"] for c in countries), reverse=True):
        bad.append("countries not ordered by twinnings")
    madrid = next((r for r in rows if counties[r[0]]["geoid"] == MADRID), None)
    if not madrid or len(madrid[4]) < MADRID_MIN:
        bad.append(f"Madrid has {len(madrid[4]) if madrid else 0} twinnings, under {MADRID_MIN}")
    if not countries or countries[0]["name"] != FIRST_COUNTRY:
        bad.append(f"first country {countries[0]['name'] if countries else None}, not {FIRST_COUNTRY}")
    if not TOTAL_RANGE[0] <= s.get("twinnings", 0) <= TOTAL_RANGE[1]:
        bad.append(f"{s.get('twinnings')} twinnings, outside {TOTAL_RANGE}")
    if size > SIZE_LIMIT_KB * 1000:
        bad.append(f"{size / 1e3:.0f} kB, over the budget of {SIZE_LIMIT_KB} kB")
    if county_of and rows and all(county_of[r[1]] < 0 for r in rows):
        bad.append("no town hex has a county")
    unplaced = {k: n for k, n in d.get("left_out", {}).items() if k.startswith("spain_") and n}
    notes = [("NOTE", f"{FILE}.json: partners in Spain left out, neither a municipality nor a settlement inside one: "
                      f"{unplaced} (DECISIONS E680)")] if unplaced else []
    if bad:
        return [("FAIL", f"{FILE}.json: " + "; ".join(bad[:6]) + (f" (+{len(bad) - 6} more)" if len(bad) > 6 else ""))] + notes
    off = sum(1 for p in places if p["county"] < 0 and not p["in_frame"])
    return notes + [("NOTE", f"{FILE}.json: {size / 1e3:.0f} kB; {off} of {sum(p['county'] < 0 for p in places)} places "
                     f"abroad lie off the map"),
            ("PASS", f"{FILE}.json: {s['towns']} municipalities, {s['twinnings']} twinnings ({len(pairs)} between two "
                     f"Spanish municipalities, listed both ways); {countries[0]['name']} first")]

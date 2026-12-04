"""Roman roads (`calzadas.json`, loaded when the map switch «Calzadas romanas» first turns on): the roads of Hispania
of the Itiner-e atlas (Pau de Soto, Zenodo 14254118, CC BY 4.0) on hex links, their km on Spanish land and the
autovías that run along them (DECISIONS F287, A361, E671, E672).

* **Steps**: every segment's line is cut into steps of STEP_KM along the map projection (spain_canadas.steps), each
  scaled so the segment adds up to its length on the ellipsoid. A step whose midpoint is not on a Spanish land hex is
  counted as outside (Portugal, France, the sea) and nowhere else.
* **Dedupe**: a few stretches are drawn twice, most of the km in Moraleja – Valverde del Fresno and Tordesillas – Toro
  (each partly on the line of another segment); Eliocroca – Basti, a main and a secondary road 21 km apart, keeps both.
  The segments are read main roads first, then in the file's order; a run of DEDUPE_RUN_KM or more of steps that each lie within DEDUPE_KM of a step of an earlier segment
  and run parallel to it (spain_canadas.Seen) does not count. The two digitisations of one road differ by more than
  the 30 m of the drove roads' dedupe, hence the wider radius.
* **Links**: every segment on hex links with the rule of the map's roads and rail (infrastructure.line_links, which
  drops a link with a foreign end). A link takes the segment of the highest class (main over secondary), then the one
  with the most length on it, then the first in the file.
* **Autovía alongside** (E672): a counted step has one when an OpenStreetMap motorway with a ref (osm_carreteras,
  class motorway) runs beside it within FOLLOW_KM, measured square to the motorway and level with one of its steps
  (to within LEVEL_KM, half a step: a bend leaves no gap, and the reach past a motorway's end is 125 m, not the km a
  plain radius would give), heading the same way (|cos| ≥ FOLLOW_COS). Only runs of
  FOLLOW_RUN_KM or more of one ref count (runs()), so crossings, short touches and short stretches of different
  motorways one after another do not. The ref is the first part of OSM's `ref` that is not a European route
  («A-66;E-803» → «A-66»); a segment names the ref with the most km along it. The three
  thresholds are conventions, and the note under the switch says so.
"""

from __future__ import annotations

import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, num, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.osm_carreteras import CLASSES as ROAD_CLASSES
from .infrastructure import line_links
from .spain_canadas import Seen, steps

FILE = "calzadas"
SOURCE = "itinere_hispania"
ROADS = "osm_carreteras"
REQUIRES = ["_world", SOURCE, ROADS, "world.json"]
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

VERSION = 1
TYPES = ("main", "secondary")  # the order is the link priority and the dedupe order
CERTS = ("certain", "conjectured", "hypothetical")
STEP_KM = 0.25  # a segment is measured in steps this long
DEDUPE_KM = 0.2  # a step this close to a parallel step of an earlier segment may be the same road drawn twice
DEDUPE_RUN_KM = 1.0  # a parallel run this long is a road drawn twice; shorter is a junction or a crossing
FOLLOW_KM = 1.0  # an autovía this close runs along the calzada (a convention)
FOLLOW_COS = 0.9  # |cos| of the angle between the two for them to head the same way, about 26° (a convention)
FOLLOW_RUN_KM = 5.0  # only runs this long count (a convention)
LEVEL_KM = STEP_KM / 2  # how far past a motorway step's ends a point still counts as level with it
MOTORWAY = ROAD_CLASSES.index("motorway")
GZIP_BUDGET = 60_000  # calzadas.json and its English overlay, gzipped: about 30 kB with the 2024 record
FOLLOW_WARN = 0.3  # an autovía along more than this share of the km is worth a look
CONJECTURED_MIN = 0.9  # the note says nearly every road is placed approximately

TEXTS = {
    "note": tr(
        "Las calzadas de Hispania del atlas Itiner-e. Casi todas tienen el trazado aproximado; las discontinuas son "
        "supuestas. No trae las de Baleares.",
        "The roads of Hispania from the Itiner-e atlas. Nearly all of them are placed approximately; the dashed ones "
        "are hypothetical. It has none in the Balearic Islands."),
    "certainty": tr(
        "Itiner-e da a cada tramo una certeza. Seguro: digitalizado con menos de 50 m de error en montaña y 200 m en "
        "llano. Aproximado: se sabe que la calzada existió y por dónde iba, pero la línea se puso con menos precisión. "
        "Supuesto: no está localizado o su existencia es una hipótesis. La clase de principal o secundaria viene sobre "
        "todo de publicaciones anteriores; cuando no la clasifican, una calzada es principal si cumple más de una de "
        "estas condiciones: tiene miliarios, sale en un itinerario antiguo o comparte buena parte del camino con una "
        "carretera importante en los mapas del siglo XIX o de principios del XX.",
        "Itiner-e gives each segment a certainty. Certain: digitised to within 50 m in mountains and 200 m on plains. "
        "Conjectured: the road is known to have existed and roughly where, but its line was placed less precisely. "
        "Hypothetical: it is not located or its existence is a hypothesis. The main or secondary class comes mostly "
        "from earlier publications; where they give none, a road is main if it meets more than one of these: it has "
        "milestones, it appears in an ancient itinerary, or it shares much of its course with a major road on "
        "the maps of the 19th or early 20th century."),
    # {km}, {cos_deg}, {run}: the thresholds
    "follow": tr(
        "Una autovía va por una calzada donde una autovía o autopista de OpenStreetMap con número corre a su lado, a "
        "{km} km o menos y en la misma dirección (con menos de unos {deg}° de diferencia), durante {run} km seguidos o "
        "más con el mismo número; lo que queda más allá de donde acaba la autovía no cuenta. Cada tramo nombra la "
        "carretera que lo sigue más kilómetros. Las tres cifras son convención nuestra, no del atlas.",
        "A motorway (autovía) runs along a Roman road where an OpenStreetMap motorway with a number runs beside it, "
        "within {km} km and heading the same way (less than about {deg}° apart), for {run} km in a row or more under "
        "the same number; what lies beyond the end of the motorway does not count. Each segment names the one that "
        "follows it furthest. The three figures are our convention, not the atlas's."),
    "caveat": tr(
        "Parte de la coincidencia viene del método: Itiner-e situó las calzadas aproximadas con mapas modernos e "
        "históricos, y, donde las publicaciones no la clasifican, seguir una gran carretera del siglo XIX es una de "
        "las señales de calzada principal. Que una autovía vaya por una calzada lo dice en parte cómo se dibujó el "
        "atlas.",
        "Part of the match comes from the method: Itiner-e placed the conjectured roads with modern and historical "
        "maps, and, where its sources give no class, following a major 19th-century road is one of the signs of a "
        "main road. That a motorway runs along a Roman road partly reflects how the atlas was drawn."),
}


# ------------------------------------------------------------------ motorways


def motorway_ref(ref: str) -> str | None:
    """The national number of an OSM ref: the first part that is not a European route («A-66;E-803» → «A-66»)."""
    parts = [p.strip() for p in (ref or "").split(";")]
    return next((p for p in parts if p and not p.upper().startswith("E-")), None)


def motorway_lines(src: dict) -> list[tuple[str, list[tuple[float, float]]]]:
    """(ref, lon/lat line) of every edge of the osm_carreteras graph that is a motorway with a national ref."""
    out = []
    nodes, refs = src["nodes"], src["refs"]
    for e, cls in enumerate(src["cls"]):
        if cls != MOTORWAY or not (ref := motorway_ref(refs[src["ref"][e]])):
            continue
        inner = src["line"][e]
        pts = [tuple(nodes[src["a"][e]])] + list(zip(inner[::2], inner[1::2])) + [tuple(nodes[src["b"][e]])]
        out.append((ref, pts))
    return out


class Motorways:
    """The steps of the motorways (point, direction, half length, ref) in buckets, to ask which refs run beside a step
    heading the same way: those with a step whose line passes within FOLLOW_KM of the point, measured square to the
    motorway, with the point level with the step give or take LEVEL_KM (so a bend leaves no gap, and the reach past a
    motorway's end is a few metres, not a km)."""

    BUCKET_KM = FOLLOW_KM + STEP_KM  # the reach of a step: FOLLOW_KM across, a step along

    def __init__(self, proj, lines: list[tuple[str, list[tuple[float, float]]]]):
        self.buckets: dict[tuple[int, int], list] = defaultdict(list)
        for ref, line in lines:
            pts = [proj(lon, lat) for lon, lat in line]
            for x, y, km, ux, uy in steps(pts, STEP_KM):
                self.buckets[self._key(x, y)].append((x, y, ux, uy, km / 2, ref))

    def _key(self, x: float, y: float) -> tuple[int, int]:
        return math.floor(x / self.BUCKET_KM), math.floor(y / self.BUCKET_KM)

    def along(self, x: float, y: float, ux: float, uy: float) -> frozenset[str]:
        bx, by = self._key(x, y)
        out = set()
        for i in (bx - 1, bx, bx + 1):
            for j in (by - 1, by, by + 1):
                for px, py, vx, vy, half, ref in self.buckets.get((i, j), ()):
                    if ref in out or abs(ux * vx + uy * vy) < FOLLOW_COS:
                        continue
                    dx, dy = x - px, y - py
                    if abs(dx * vx + dy * vy) <= half + LEVEL_KM and abs(dx * vy - dy * vx) <= FOLLOW_KM:
                        out.add(ref)  # level with the step and close, square to the motorway
        return frozenset(out)


# ------------------------------------------------------------------ km


def rank(road: dict) -> int:
    """A segment's class priority: 0 for a main road, 1 for a secondary one."""
    return TYPES.index(road["type"])


def order(roads: list[dict]) -> list[int]:
    """The segments in the order the dedupe reads them: main roads first, then the file's order."""
    return sorted(range(len(roads)), key=lambda k: (rank(roads[k]), k))


def runs(marks: list[tuple[float, frozenset[str]] | None]) -> tuple[Counter, float]:
    """The motorways along a line of steps, each (km, refs alongside) or None when not counted: per ref the km of its
    runs of FOLLOW_RUN_KM or more in a row (a step without that ref ends its run, so short stretches of different
    motorways one after another do not add up), and the km of the steps in any such run."""
    follow, inrun, open_ = Counter(), set(), {}

    def close(ref):
        idx = open_.pop(ref)
        km = sum(marks[i][0] for i in idx)
        if km >= FOLLOW_RUN_KM:
            follow[ref] += km
            inrun.update(idx)

    for i, m in enumerate(marks):
        refs = m[1] if m else frozenset()
        for ref in [r for r in open_ if r not in refs]:
            close(ref)
        for ref in refs:
            open_.setdefault(ref, []).append(i)
    for ref in list(open_):
        close(ref)
    return follow, sum(marks[i][0] for i in inrun)


def measure(grid: HexGrid, proj, owner: list[int], roads: list[dict], motorways: Motorways | None = None) -> dict:
    """Per segment its km on Spanish land (`land`), those counted after the dedupe (`km`), the km each ref runs along
    it and the km with any ref alongside (`follow`, `followed`: runs(); none without `motorways`), the counted steps
    (segment, x, y, km) and the km left out: outside Spain's land, drawn twice."""
    counted, land, followed = [0.0] * len(roads), [0.0] * len(roads), [0.0] * len(roads)
    follow = [Counter() for _ in roads]
    kept: list[tuple[int, float, float, float]] = []
    outside = removed = 0.0
    seen = Seen(DEDUPE_KM)
    for k in order(roads):
        r = roads[k]
        lines = [[proj(lon, lat) for lon, lat in part] for part in r["line"]]
        drawn = sum(math.dist(a, b) for pts in lines for a, b in zip(pts, pts[1:]))
        if drawn == 0:
            continue
        scale = r["km"] / drawn
        mine = []
        for pts in lines:
            # each step: (km, refs, x, y) when counted, None when outside or drawn twice (which break a follow run)
            marks: list[tuple[float, frozenset[str], float, float] | None] = []
            twice: list[int] = []  # the steps in a row along an earlier segment

            def close_twice():
                nonlocal removed
                km = sum(marks[i][0] for i in twice)
                if km >= DEDUPE_RUN_KM:
                    removed += km
                    for i in twice:
                        marks[i] = None
                twice.clear()

            for x, y, km, ux, uy in steps(pts, STEP_KM):
                mine.append((x, y, ux, uy))
                c = grid.cell_at(x, y)
                if c < 0 or owner[c] < 0:
                    outside += km * scale
                    close_twice()
                    marks.append(None)
                    continue
                land[k] += km * scale
                marks.append((km * scale, motorways.along(x, y, ux, uy) if motorways else frozenset(), x, y))
                if seen.along(x, y, ux, uy):
                    twice.append(len(marks) - 1)
                else:
                    close_twice()
            close_twice()
            for m in marks:
                if m is not None:
                    counted[k] += m[0]
                    kept.append((k, m[2], m[3], m[0]))
            refs, km = runs([m and m[:2] for m in marks])
            follow[k] += refs
            followed[k] += km
        seen.add(mine)
    return {"km": counted, "land": land, "follow": follow, "followed": followed, "steps": kept, "outside": outside,
            "removed": removed}


def links(grid: HexGrid, proj, owner: list[int], roads: list[dict]) -> list[tuple[int, int, int]]:
    """[(a, b, segment)]: each link a segment runs along, with the segment of the highest class there, then the most
    length on it (its km spread evenly over its links), then the first in the file."""
    weight: dict[tuple[int, int], Counter] = defaultdict(Counter)
    for k, r in enumerate(roads):
        ls = list(line_links(grid, proj, owner, r["line"]))
        for ab in ls:
            weight[ab][k] += r["km"] / len(ls)
    return [(a, b, min(by, key=lambda k: (rank(roads[k]), -by[k], k)))
            for (a, b), by in sorted(weight.items())]


# ------------------------------------------------------------------ the file


def rules() -> dict[str, Text]:
    deg = round(math.degrees(math.acos(FOLLOW_COS)))
    follow = {lang: TEXTS["follow"][lang].format(km=num(FOLLOW_KM, None, lang), deg=deg, run=num(FOLLOW_RUN_KM, None, lang))
              for lang in ("es", "en")}
    return {"note": TEXTS["note"], "certainty": TEXTS["certainty"], "follow": tr(follow["es"], follow["en"]),
            "caveat": TEXTS["caveat"]}


def calzadas(world: dict, proj, src: dict, src_vintage: str, roads_src: dict, osm_vintage: str) -> dict:
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    roads = src["roads"]
    m = measure(grid, proj, owner, roads, Motorways(proj, motorway_lines(roads_src)))
    raw_links = links(grid, proj, owner, roads)
    keep = sorted({k for *_, k in raw_links})  # the segments on the map: a link shows each one's tooltip
    idx = {k: n for n, k in enumerate(keep)}
    hidden = [k for k, km in enumerate(m["km"]) if km > 0 and k not in idx]  # counted, every link taken by another
    segments = []
    for k in keep:
        r, f = roads[k], m["follow"][k]
        ref = min(f, key=lambda x: (-f[x], x)) if f else None
        segments.append({"name": r["name"], "type": r["type"], "cert": r["cert"], "bib": r["bib"],
                         "km": round(m["land"][k], 1), "follow": {"ref": ref, "km": round(f[ref], 1)} if ref else None})
    every = range(len(roads))
    by = lambda field, value: sum(m["km"][k] for k in every if roads[k][field] == value)
    followed = lambda ks: sum(m["followed"][k] for k in ks)
    totals = {"km": round(sum(m["km"]), 1), **{f"km_{t}": round(by("type", t), 1) for t in TYPES},
              **{f"km_{c}": round(by("cert", c), 1) for c in CERTS},
              "km_removed": round(m["removed"], 1), "km_outside": round(m["outside"], 1), "segments": len(segments),
              "segments_followed": sum(1 for s in segments if s["follow"]),
              "segments_hidden": len(hidden), "km_hidden": round(sum(m["km"][k] for k in hidden), 1),
              "km_followed": round(followed(every), 1),
              "km_followed_main": round(followed([k for k in every if roads[k]["type"] == "main"]), 1),
              "follow": {"km": FOLLOW_KM, "cos": FOLLOW_COS, "run_km": FOLLOW_RUN_KM}}
    return {"version": VERSION, "source": SOURCE, "vintage": src_vintage, "doi": src["doi"], "licence": "CC BY 4.0",
            "attribution": tr(src["attribution"], src["attribution"].replace("«", "“").replace("»", "”")),
            "osm_vintage": osm_vintage, "rules": rules(), "segments": segments,
            "links": [[a, b, idx[k]] for a, b, k in raw_links], "totals": totals}


def build() -> None:
    world = load_interim("_world")
    proj = active().world_projection(world)
    src = load_interim_payload(SOURCE)
    osm = load_interim_payload(ROADS)
    doc = calzadas(world, proj, src["data"], src["vintage"], osm["data"], osm["vintage"])
    write_web(f"{FILE}.json", doc)
    t = doc["totals"]
    refs = Counter()
    for s in doc["segments"]:
        if s["follow"]:
            refs[s["follow"]["ref"]] += round(s["follow"]["km"])
    print(f"    {t['km']:,.0f} km on Spanish land (main {t['km_main']:,.0f}, secondary {t['km_secondary']:,.0f}; "
          f"certain {t['km_certain']:,.0f}, hypothetical {t['km_hypothetical']:,.0f}), {t['km_removed']:,.0f} km drawn "
          f"twice and {t['km_outside']:,.0f} km outside left out; {t['segments']} segments, {len(doc['links'])} links; "
          f"an autovía along {t['km_followed']:,.0f} km ({t['km_followed_main']:,.0f} of main roads), "
          f"{t['segments_followed']} segments; top refs {refs.most_common(6)}")


# ------------------------------------------------------------------ check


def gzip_size(web_dir: Path) -> int:
    return sum(len(gzip.compress(p.read_bytes(), 9)) for p in sorted(Path(web_dir).glob(f"{FILE}*.json")))


def problems(doc: dict, world: dict) -> list[str]:
    """What calzadas.json must hold against world.json."""
    g = world["grid"]
    grid, owner = HexGrid(g["radius"], g["cols"], g["rows"]), world["owner"]
    segs, links_, bad = doc.get("segments") or [], doc.get("links") or [], []
    if not segs or not links_:
        return ["an empty network"]
    enum = [s["name"] for s in segs if s["type"] not in TYPES or s["cert"] not in CERTS]
    if enum:
        bad.append(f"segments: {len(enum)} with a type or certainty outside its set, e.g. {enum[:2]}")
    n = grid.size
    linkbad = [l for l in links_ if not (0 <= l[0] < l[1] < n and l[1] in grid.neighbours(l[0])
                                         and -2 not in (owner[l[0]], owner[l[1]]) and 0 <= l[2] < len(segs))]
    if linkbad:
        bad.append(f"links: {len(linkbad)} bad (not neighbours, a foreign end or a segment out of range), "
                   f"e.g. {linkbad[:2]}")
    if len({tuple(l[:2]) for l in links_}) != len(links_):
        bad.append("links: a pair of hexes twice")
    return bad


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json not built (Spain only; run: build spain_calzadas --country es)")]
    read = lambda name: json.loads((web_dir / name).read_text(encoding="utf-8"))
    doc = read(f"{FILE}.json")
    out = []
    if bad := problems(doc, read("world.json")):
        out.append(("FAIL", f"{FILE}.json: " + "; ".join(bad)))
    size = gzip_size(web_dir)
    if size > GZIP_BUDGET:
        out.append(("FAIL", f"{FILE}.json: {size / 1e3:.0f} kB gzipped with its overlay, over {GZIP_BUDGET / 1e3:.0f} kB"))
    t = doc.get("totals") or {}
    if t.get("km") and t["km_followed"] / t["km"] > FOLLOW_WARN:
        out.append(("WARN", f"{FILE}.json: an autovía along {t['km_followed'] / t['km']:.0%} of the km, over "
                            f"{FOLLOW_WARN:.0%}: look at the rule"))
    if t.get("km") and t["km_conjectured"] / t["km"] < CONJECTURED_MIN:
        out.append(("WARN", f"{FILE}.json: only {t['km_conjectured'] / t['km']:.0%} of the km conjectured; the note "
                            "says nearly all are approximate"))
    if not any(lv == "FAIL" for lv, _ in out):
        out.append(("PASS", f"{FILE}.json: {t['km']:,.0f} km on Spanish land, {len(doc['links'])} links, "
                            f"{t['segments_followed']} segments with an autovía alongside, {size / 1e3:.0f} kB gzipped"))
    return out

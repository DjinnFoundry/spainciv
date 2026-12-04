"""Data quality of the 5 km map against the 10 km one, read from both worktrees' sites/es/data, their `_world`
interim, the ETOPO1 interim and the build logs. Writes the "quality" key of results.json.

usage: uv run python experiments/celdas-5km/quality.py <base worktree> <5 km worktree> <log folder>
  (run from the 5 km worktree: the game measure runs the repo's own puzzle.js in node on each data folder)

Every figure is counted from those files; nothing is estimated here.
"""

from __future__ import annotations

import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from results import update  # noqa: E402

from pipeline.build.node_site import LOAD, run as node_run  # noqa: E402
from pipeline.core.hexgrid import HexGrid  # noqa: E402
from pipeline.countries import COUNTRIES  # noqa: E402

ES = COUNTRIES["es"]
LAND = 0  # world.json water code of a land hex
FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # world.py: ETOPO samples below this in a land hex are sea floor
CALIBRATED = {"flat": 0.26, "hills": 0.56, "mountains": 0.18}  # countries/es.py relief_std_m comment
VERSIONS = ("base", "exp")


def load(path: Path):
    return json.loads(path.read_text())


class Map:
    """One version: world.json, its grid, its Spanish land hexes and their land neighbours."""

    def __init__(self, wt: Path):
        self.wt = wt
        self.data = wt / "sites/es/data"
        self.world = load(self.data / "world.json")
        self.grid = HexGrid(**self.world["grid"])
        w = self.world
        self.land = [i for i in range(self.grid.size) if w["owner"][i] >= 0 and w["water"][i] == LAND]
        self.is_land = bytearray(self.grid.size)
        for i in self.land:
            self.is_land[i] = 1
        self.nb = {i: [j for j in self.grid.neighbours(i) if self.is_land[j]] for i in self.land}
        self.lenses = {l["id"]: l for l in load(self.data / "lenses.json")["lenses"]}

    def values(self, lens: dict):
        if isinstance(lens.get("values"), list):
            return lens["values"]
        ref = lens.get("values_from")
        if ref:
            return load(self.data / f"{ref}.json")["values"]
        return None


# --- (1) grid ---------------------------------------------------------------------------------------------------------

def grid_counts(m: Map) -> dict:
    states = load(m.data / "states.json")
    community = {s["fips"]: s["community"]["name"] for s in states}
    fips = [s["fips"] for s in m.world["states"]]
    owner = m.world["owner"]
    by_prov = Counter(owner[i] for i in m.land)
    by_comm = Counter(community[fips[k]] for k in by_prov.elements())
    county = m.world["county"]
    per_muni = Counter(county[i] for i in m.land if county[i] >= 0)
    return {
        "cells": m.grid.size, "cols": m.grid.cols, "rows": m.grid.rows, "radius_km": m.grid.radius,
        "hex_km2": round(1.5 * math.sqrt(3) * m.grid.radius ** 2, 2),
        "land_hexes": len(m.land),
        "by_province": {m.world["states"][k]["name"]: n for k, n in sorted(by_prov.items())},
        "by_community": dict(sorted(by_comm.items())),
        "municipalities": len(m.world["counties"]),
        "municipalities_main_of_a_hex": len(per_muni),
        "median_hexes_per_municipality": statistics.median(per_muni.values()),
        "mean_hexes_per_municipality": round(sum(per_muni.values()) / len(per_muni), 2),
        "max_hexes_per_municipality": max(per_muni.values()),
    }


# --- (5a) per-hex lens values: repeats and patches ----------------------------------------------------------------------

def patches(m: Map, v: list) -> int:
    """Connected runs of land hexes with the same non-null value."""
    seen = bytearray(m.grid.size)
    n = 0
    for i in m.land:
        if seen[i] or v[i] is None:
            continue
        n += 1
        stack = [i]
        seen[i] = 1
        while stack:
            c = stack.pop()
            for j in m.nb[c]:
                if not seen[j] and v[j] == v[c]:
                    seen[j] = 1
                    stack.append(j)
    return n


def lens_stats(m: Map, v: list, domain=None) -> dict:
    county = m.world["county"]
    vals = [v[i] for i in m.land if v[i] is not None]
    nums = [x for x in vals if isinstance(x, (int, float)) and not isinstance(x, bool)]
    owner = m.world["owner"]
    by_prov: dict[int, set] = {}
    for i in m.land:
        if v[i] is not None:
            by_prov.setdefault(owner[i], set()).add(v[i])
    flat = mono = with_nb = 0
    for i in m.land:
        if v[i] is None or not m.nb[i]:
            continue
        with_nb += 1
        same = all(v[j] == v[i] for j in m.nb[i])
        flat += same
        mono += same and all(county[j] == county[i] for j in m.nb[i])
    out = {
        "non_null": len(vals), "non_zero": sum(1 for x in vals if x), "non_zero_share": round(sum(1 for x in vals if x) / len(m.land), 4),
        "patches": patches(m, v),
        "flat_share": round(flat / with_nb, 4) if with_nb else None,  # same value as every land neighbour
        "one_municipality_flat_share": round(mono / with_nb, 4) if with_nb else None,  # ... and they are all its municipality
        # one value per province: a province source, where more hexes add nothing but more copies
        "province_level": bool(by_prov) and all(len(x) == 1 for x in by_prov.values()),
    }
    if nums:
        out |= {"sum": round(sum(nums), 3), "mean": round(sum(nums) / len(nums), 5), "max": max(nums), "min": min(nums)}
        if domain and len(domain) == 2 and all(isinstance(d, (int, float)) for d in domain):
            out["above_domain"] = sum(1 for x in nums if x > domain[1])
            out["below_domain"] = sum(1 for x in nums if x < domain[0])
    return out


def extra_repeat_share(a: dict, b: dict, land_a: int, land_b: int) -> float | None:
    """Of the land hexes the 5 km map adds, the share that adds no new patch of distinct value."""
    extra = land_b - land_a
    return round(1 - (b["patches"] - a["patches"]) / extra, 4) if extra > 0 else None


def all_lenses(maps: dict[str, Map]) -> dict:
    out = {}
    base, exp = maps["base"], maps["exp"]
    for lid, lens in base.lenses.items():
        if lid not in exp.lenses:
            continue
        va, vb = base.values(lens), exp.values(exp.lenses[lid])
        if not (va and vb and len(va) == base.grid.size and len(vb) == exp.grid.size):
            continue
        if not any(isinstance(x, (int, float)) for x in va if x is not None):
            continue
        a = lens_stats(base, va, lens.get("domain"))
        b = lens_stats(exp, vb, exp.lenses[lid].get("domain"))
        row = {"source": lens.get("source"), "unit": lens.get("unit"), "domain": {"base": lens.get("domain"), "exp": exp.lenses[lid].get("domain")},
               "base": a, "exp": b, "extra_repeat_share": extra_repeat_share(a, b, len(base.land), len(exp.land))}
        if a.get("sum") and b.get("sum") and a.get("mean"):
            sr, mr = b["sum"] / a["sum"], b["mean"] / a["mean"]
            row |= {"sum_ratio": round(sr, 3), "mean_ratio": round(mr, 3),
                    "kind": "extensive" if mr < 0.5 and 0.6 < sr < 1.6 else "intensive" if 0.7 < mr < 1.4 else "other"}
        out[lid] = row
    return out


def municipal_variation(m: Map, v: list) -> dict:
    """Hexes whose value differs from the most common value of their municipality's hexes (census sections, E594)."""
    county = m.world["county"]
    by = {}
    for i in m.land:
        if v[i] is not None and county[i] >= 0:
            by.setdefault(county[i], []).append(v[i])
    mode = {k: Counter(xs).most_common(1)[0][0] for k, xs in by.items()}
    differ = sum(1 for i in m.land if v[i] is not None and county[i] >= 0 and v[i] != mode[county[i]])
    varied = sum(1 for xs in by.values() if len(set(xs)) > 1)
    return {"hexes_differing_from_municipal_mode": differ, "municipalities_with_varied_hexes": varied,
            "multi_hex_municipalities": sum(1 for xs in by.values() if len(xs) > 1)}


# --- (5b) relief --------------------------------------------------------------------------------------------------------

def relief(maps: dict[str, Map]) -> dict:
    etopo = load(maps["exp"].wt / "data/interim/es/etopo_es.json")
    etopo = etopo.get("data", etopo)
    out = {}
    for tag, m in maps.items():
        world = load(m.wt / "data/interim/es/_world.json")
        world = world.get("data", world)
        proj = ES.world_projection(world)
        grid = HexGrid(**world["grid"])
        n = [0] * grid.size
        s1 = [0.0] * grid.size
        s2 = [0.0] * grid.size
        for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
            if alt < LAND_MIN_ALT_M:
                continue
            i = grid.cell_at(*proj(lon, lat))
            if i < 0 or not m.is_land[i] or proj.occluded(lon, lat):
                continue
            n[i] += 1
            s1[i] += alt
            s2[i] += alt * alt
        counts = sorted(n[i] for i in m.land)
        sd = sorted(math.sqrt(max(0.0, s2[i] / n[i] - (s1[i] / n[i]) ** 2)) for i in m.land if n[i])
        q = lambda xs, p: xs[min(len(xs) - 1, int(p * len(xs)))]  # noqa: E731
        rel = Counter(m.world["relief"][i] for i in m.land)
        L = len(m.land)
        out[tag] = {
            "samples_per_land_hex": {"min": counts[0], "p5": q(counts, 0.05), "p10": q(counts, 0.10), "median": statistics.median(counts),
                                     "under_4": sum(1 for c in counts if c < 4), "zero": sum(1 for c in counts if c == 0)},
            "shares": {"flat": round(rel[FLAT] / L, 4), "hills": round(rel[HILLS] / L, 4), "mountains": round(rel[MOUNTAINS] / L, 4),
                       "peaks": round(rel[PEAKS] / L, 4)},
            "peaks_hexes": rel[PEAKS],
            # the std thresholds that would give the calibrated 26 / 56 / 18 % (percentiles of the land hexes' ETOPO std;
            # before the valley-floor easing and the altitude rules of world.classify_relief)
            "std_threshold_for_calibrated": {"hills": round(q(sd, CALIBRATED["flat"]), 1),
                                             "mountains": round(q(sd, 1 - CALIBRATED["mountains"]), 1)},
            "std_median": round(statistics.median(sd), 1),
        }
    return out


# --- (5c) gridded sources -----------------------------------------------------------------------------------------------

def strictly_between(m: Map, v: list, hi: float) -> dict:
    nz = [v[i] for i in m.land if v[i]]
    part = sum(1 for x in nz if 0 < x < hi)
    return {"non_zero": len(nz), "partial": part, "partial_share_of_non_zero": round(part / len(nz), 4) if nz else None}


def gridded(maps: dict[str, Map], logs: dict[str, str]) -> dict:
    out = {}
    for tag, m in maps.items():
        row = {}
        clima = load(m.data / "clima.json")
        pts = clima["points"]
        row["clima"] = {"cells_with_value": len(clima["cells"]), "land_hexes": len(m.land),
                        "nearest_point": pts.count(0), "nearest_point_share": round(pts.count(0) / len(m.land), 4),
                        "no_value": len(m.land) - len(clima["cells"]),
                        "no_value_share": round((len(m.land) - len(clima["cells"])) / len(m.land), 4),
                        "points_per_hex_median": statistics.median(p for p in pts if p)}
        sismo = load(m.data / "sismo.json")
        row["sismo_pga_hexes"] = sum(1 for i in m.land if sismo["pga"][i] is not None)
        fauna = {}
        for lid in ("lynx", "bear", "wolf", "imperial_eagle", "bearded_vulture", "caza_conejo", "caza_corzo", "caza_jabali"):
            lens = m.lenses.get(lid)
            v = m.values(lens) if lens else None
            if v and len(v) == m.grid.size:
                dom = lens.get("domain") or [0, 1]
                fauna[lid] = strictly_between(m, v, dom[1] if dom[1] in (1, 100) else 1)
        cp = m.data / "cazador_presa.json"
        if cp.exists():
            doc = load(cp)
            for lid, lens in (doc.get("lenses") or {}).items() if isinstance(doc.get("lenses"), dict) else ():
                v = lens.get("values")
                if isinstance(v, list) and len(v) == m.grid.size:
                    fauna[f"cazador_presa.{lid}"] = strictly_between(m, v, 100 if max((x or 0) for x in v) > 1 else 1)
        row["eea_ieet_10km_squares"] = fauna
        row["log_lines"] = [l.strip() for l in logs[tag].splitlines()
                            if re.search(r"nearest point|squares,|hexes with a PGA|without a grid value|PVGIS|pvgis", l)][:40]
        out[tag] = row
    return out


# --- (5d) extensive layers: counts and sums per hex -----------------------------------------------------------------------

def per_cell(cells) -> Counter:
    return Counter(c for c in cells if c is not None and c >= 0)


def extensive(maps: dict[str, Map]) -> dict:
    out = {}
    for tag, m in maps.items():
        row = {}
        res = load(m.data / "resources.json")
        row["resource_icons"] = dict(sorted(Counter(x["type"] for x in res["items"]).items()))
        row["resource_icons_total"] = len(res["items"])
        wonders = load(m.data / "wonders.json")["wonders"]
        row["wonders"] = {"n": len(wonders), "cells": len(per_cell(w.get("cell") for w in wonders)),
                          "max_per_hex": max(per_cell(w.get("cell") for w in wonders).values())}
        ppl = load(m.data / "personajes.json")["people"]
        pc = per_cell(p.get("cell") for p in ppl)
        row["personajes"] = {"people": len(ppl), "hexes": len(pc), "max_per_hex": max(pc.values()),
                             "non_zero_share": round(len(pc) / len(m.land), 4)}
        ch = load(m.data / "chimeneas.json")
        for pol in ("co2", "nox"):
            tons = Counter()
            for f in ch["facilities"]:
                if pol in f.get("r", {}) and f.get("cell", -1) >= 0:
                    tons[f["cell"]] += f["r"][pol][0]
            dom = ch["pollutants"][pol]["domain"]
            row[f"chimeneas_{pol}"] = {"hexes": len(tons), "max_t_per_hex": round(max(tons.values()), 1),
                                       "above_domain": sum(1 for t in tons.values() if t > dom[1]),
                                       "below_domain": sum(1 for t in tons.values() if t < dom[0]), "domain": dom}
        can = load(m.data / "canadas.json")["lens"]
        cv = can["values"]
        nz = [cv[i] for i in m.land if cv[i]]
        row["canadas_km"] = {"hexes": len(nz), "non_zero_share": round(len(nz) / len(m.land), 4), "max": max(nz),
                             "domain": can["domain"], "above_domain": sum(1 for x in nz if x > can["domain"][1])}
        bal = load(m.data / "balnearios.json")
        row["balnearios"] = {"spas": len(bal["spas"]), "hexes": len(per_cell(s.get("cell") for s in bal["spas"])),
                             "max_per_hex": max(per_cell(s.get("cell") for s in bal["spas"]).values())}
        fi = load(m.data / "fiestas.json")["fiestas"]
        fc = per_cell(c for f in fi for c in f.get("cells", []))
        row["fiestas_hexes"] = {"hexes": len(fc), "max_per_hex": max(fc.values())}
        out[tag] = row
    return out


# --- (5d') sparse point sources: how many land hexes hold none, and how uneven the counts are ------------------------------

def point_counts(m: Map, cells) -> dict:
    """Points per land hex: the share of land hexes with none, and the coefficient of variation of the count over
    all land hexes (zeros included)."""
    c = per_cell(cells)
    xs = [c.get(i, 0) for i in m.land]
    mean = sum(xs) / len(xs)
    sd = statistics.pstdev(xs)
    return {"points": sum(c.values()), "hexes": sum(1 for x in xs if x), "zero_share": round(xs.count(0) / len(xs), 4),
            "max_per_hex": max(xs), "cv": round(sd / mean, 2) if mean else None}


def points(maps: dict[str, Map]) -> dict:
    out = {}
    for tag, m in maps.items():
        infra = load(m.data / "infrastructure.json")
        out[tag] = {
            "airports": point_counts(m, (a.get("cell") for a in infra["airports"])),
            "ports": point_counts(m, (a.get("cell") for a in infra["ports"])),
            "spas": point_counts(m, (s.get("cell") for s in load(m.data / "balnearios.json")["spas"])),
            "battles": point_counts(m, (b.get("cell") for b in load(m.data / "batallas.json")["battles"])),
            "earthquakes": point_counts(m, (q.get("cell") for q in load(m.data / "sismo.json")["quakes"])),
            "wonders": point_counts(m, (w.get("cell") for w in load(m.data / "wonders.json")["wonders"])),
            "personajes": point_counts(m, (p.get("cell") for p in load(m.data / "personajes.json")["people"])),
        }
    return out


# --- (5e) the daily game --------------------------------------------------------------------------------------------------

GAME = LOAD + """
const P = await import('./web/js/ext/game/puzzle.js');
const names = [...w.raw.counties, ...w.raw.states, ...cities].map((x) => x.name);
const files = { w, proj, lenses, names, cities, people: load('personajes').people, wonders: load('wonders').wonders,
                resources: load('resources'), infrastructure: load('infrastructure') };
await lensValues(P.LENS_IDS);
const g = P.gameData({ ...files, battles: load('batallas'), silos: load('silos') });
const pool = g.pool;
"""


def game(maps: dict[str, Map]) -> dict:
    out = {}
    body = """
        const rows = Array.from({ length: 365 }, (_, k) => P.candidates(g, P.dailyCell(pool, k + 1)));
        const median = (k) => { const a = rows.map((r) => r[k]).sort((x, y) => x - y); return a[a.length >> 1]; };
        const day1 = P.dailyCell(pool, 1);
        const kmWin = P.HIT_KM, R = w.grid.R;
        out({ land: g.land.length, pool: pool.length, medians: [0, 1, 2, 3, 4, 5].map(median),
              first: Math.min(...rows.map((r) => r[0])), fifth: Math.max(...rows.map((r) => r[4])),
              allFirst: Math.min(...pool.map((c) => P.candidates(g, c)[0])),
              day1: { cell: day1, municipality: w.raw.counties[w.raw.county[day1]].name, candidates: P.candidates(g, day1) },
              hit_km: kmWin, hexes_across_hit_radius: +(2 * kmWin / (Math.sqrt(3) * R)).toFixed(2),
              min_kinds: P.MIN_KINDS, min_first: P.MIN_FIRST, distinct: P.DISTINCT });
    """
    for tag, m in maps.items():
        out[tag] = node_run(body, "es", m.data, GAME)
    return out


# --- (5f) Unciv ----------------------------------------------------------------------------------------------------------

def unciv(maps: dict[str, Map]) -> dict:
    tiles = {}
    out = {}
    for tag, m in maps.items():
        doc = load(m.data / "unciv.json")
        tl = doc["map"]["tileList"]
        key = lambda t: (t["position"]["x"], t["position"]["y"])  # noqa: E731
        tiles[tag] = {key(t): t for t in tl}
        terr = Counter(t["baseTerrain"] for t in tl)
        feat = Counter(f for t in tl for f in t.get("terrainFeatures", []))
        resc = Counter(t["resource"] for t in tl if t.get("resource"))
        nat = doc["summary"].get("national_land_tiles")
        out[tag] = {"tiles": len(tl), "land_tiles": doc["summary"].get("land_tiles"), "national_land_tiles": nat,
                    "tile_km": doc["summary"].get("tile_km"),
                    "fine_land_hexes_per_national_tile": round(len(m.land) / nat, 2) if nat else None,
                    "terrain": dict(sorted(terr.items())),
                    "features": dict(sorted(feat.items())), "resources": dict(sorted(resc.items())),
                    "resources_total": sum(resc.values())}
    a, b = tiles["base"], tiles["exp"]
    changed = sum(1 for k in a if k in b and (a[k]["baseTerrain"], sorted(a[k].get("terrainFeatures", [])))
                  != (b[k]["baseTerrain"], sorted(b[k].get("terrainFeatures", []))))
    base_terrain_changed = sum(1 for k in a if k in b and a[k]["baseTerrain"] != b[k]["baseTerrain"])
    ra = {(k, a[k]["resource"]) for k in a if a[k].get("resource")}
    rb = {(k, b[k]["resource"]) for k in b if b[k].get("resource")}
    kinds_a, kinds_b = Counter(r for _, r in ra), Counter(r for _, r in rb)
    out["diff"] = {"tiles_terrain_or_feature_changed": changed, "tiles_base_terrain_changed": base_terrain_changed,
                   "resources_same_tile": len(ra & rb), "resources_only_base": len(ra - rb), "resources_only_exp": len(rb - ra),
                   "resource_count_change": {r: kinds_b[r] - kinds_a[r] for r in sorted(set(kinds_a) | set(kinds_b)) if kinds_b[r] != kinds_a[r]}}
    return out


def main(base_wt: Path, exp_wt: Path, logdir: Path) -> None:
    maps = {"base": Map(base_wt), "exp": Map(exp_wt)}
    def last_log(v: str) -> str:  # build-<v>.log, or the last round of runrounds.sh (build-<v>-r<n>.log)
        files = sorted(logdir.glob(f"build-{v}-r*.log")) or [logdir / f"build-{v}.log"]
        return files[-1].read_text()

    logs = {"base": last_log("base"), "exp": last_log("5km")}
    q = {"grid": {t: grid_counts(m) for t, m in maps.items()}}
    print("grid", {t: {k: v for k, v in g.items() if not k.startswith("by_")} for t, g in q["grid"].items()})
    q["lenses"] = all_lenses(maps)
    sec = {}
    for lid in ("participacion", "voto", "income", "age", "density"):
        if lid in maps["base"].lenses:
            sec[lid] = {t: municipal_variation(m, m.values(m.lenses[lid])) for t, m in maps.items()}
    q["municipal_variation"] = sec
    q["relief"] = relief(maps)
    print("relief", q["relief"])
    q["gridded"] = gridded(maps, logs)
    q["extensive"] = extensive(maps)
    q["points"] = points(maps)
    print("points", q["points"])
    prov = sorted(k for k, v in q["lenses"].items() if v["exp"].get("province_level"))
    q["province_level_lenses"] = {"n": len(prov), "ids": prov}
    q["game"] = game(maps)
    print("game", q["game"])
    q["unciv"] = unciv(maps)
    print("unciv", q["unciv"]["diff"])
    # the no-go rule on data: more than half of the extra land hexes only repeat a value
    reps = {k: v["extra_repeat_share"] for k, v in q["lenses"].items() if v["extra_repeat_share"] is not None}
    q["extra_repeat_summary"] = {"lenses": len(reps), "median": statistics.median(reps.values()) if reps else None,
                                 "over_half": sum(1 for x in reps.values() if x > 0.5), "density": reps.get("density")}
    print("repeat", q["extra_repeat_summary"])
    update("quality", q)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))

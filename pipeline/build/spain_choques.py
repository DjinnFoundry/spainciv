"""choques_animales.json: the DGT's road accidents with an animal involved in 2025 (crashes in the code), each placed at
its road and km, for the lens and panel of web/js/ext/choques (DECISIONS A391-A393, E701-E703, F297; docs/DATA_CONTRACTS.md).

* **Crashes**: every row of the DGT's microdata (dgt_animales): province, road, km, month, hour, the animal and the
  victims. The DGT publishes no crash in Cataluña or the País Vasco; their land hexes are `out_cells`.
* **Placement** (A392): the IGN's road kilometre posts with each road's name (ign_hitos). A road name is compared
  normalised (`norm`: upper case, no spaces, hyphens or dots). Each post's province is the SIANE municipality it stands
  in; posts are indexed by (name, province, km), and the posts of one key more than AMBIGUOUS_KM from their mean make
  that key ambiguous. A crash at km x of road r in province p takes the posts of (r, p) at floor(x) and ceil(x): with
  both, the point between them in proportion, unless they stand more than GAP_KM apart (then one of them is not where
  its km is, and the crash is left out); with one or none, the nearest post within NEAR_KM of x.
  What is left out, by reason: `noroad` (no road in the row), `noname` (no post of that road name in the province),
  `nopost` (no post near that km), `ambiguous`, `gap` (the two posts too far apart for a straight line between them),
  `offland` (the point is on no Spanish land hex within COAST_RINGS).
* **Hexes**: a point goes to its hex through the world projection (the Canaries in their inset); a point on sea, on
  foreign land or on a hex of Cataluña or the País Vasco goes to the nearest hex of a published province within
  COAST_RINGS (the traffic rule, E166 (3)), preferring the crash's province.
* **Agreement**: a placed crash whose row has a municipality (those of 5,000 residents or more) is measured against
  that municipality's SIANE outline: inside, within 2 km, within 5 km, farther.

The species groups use the DGT's own labels and its wild/domestic column (dgt_animales), never a code table of ours.
The browser counts what each filter shows; the file holds one entry per crash, in columns.
"""

from __future__ import annotations

import gzip
import json
import math
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from ..core.geo import flat_km
from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es import health_places as hp
from ..sources.es.cartociudad import CREDIT as CARTOCIUDAD_CREDIT
from ..sources.es.ign_hitos import CREDIT as IGN_CREDIT
from ..sources.es.provinces import COMMUNITIES
from .cities import nearest_land
from .spain_cazador import SPECIES as HUNTED
from .spain_mudarte import land_neighbours
from .texts_es import date_text

DGT, IGN = "dgt_animales", "ign_hitos"
REQUIRES = ["_world", "siane", DGT, IGN]
FILE = "choques_animales"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

VERSION = 1
GAP_KM = 3.0  # two posts farther apart than this are not joined by a straight line
NEAR_KM = 1.0  # without two posts to join, a post this close to the crash's km
AMBIGUOUS_KM = 2.0  # posts of one (road, province, km) farther than this from their mean make it ambiguous
COAST_RINGS = 1
OUT_COMMUNITIES = ("09", "16")  # Cataluña, País Vasco: the DGT publishes neither
REASONS = ("noroad", "noname", "nopost", "ambiguous", "gap", "offland")
MIN_PLACED = 0.95  # check(): share of crashes placed (96.2 % on 4 Dec 2026)
MIN_AGREEMENT = 0.98  # check(): placed crashes with a municipality inside it or within 2 km (99.7 %)
GZIP_BUDGET = 200_000  # check(): the file gzipped, the lens's first download

# The panel's species buttons, in order: a DGT label (TIPO_ANIMAL_1F) or the rest of a kind (TIPO_ANIMAL_2F).
GROUPS = [
    ("jabali", {"label": "Jabalí"}), ("corzo", {"label": "Corzo"}), ("ciervo", {"label": "Ciervo"}),
    ("perro", {"label": "Canino"}), ("otros_silv", {"kind": "wild"}), ("otros_dom", {"kind": "domestic"}),
    ("sin_id", {"kind": "unknown"}),
]
RAMP = ["#2a1d14", "#4d3220", "#77492a", "#a26432", "#cc863c", "#efb257", "#ffe08a"]


def norm(road: str | None) -> str:
    """A road name to compare: upper case, without spaces, hyphens or dots («N-234» and «N 234» match)."""
    return "".join(ch for ch in (road or "").upper() if ch not in " -.")


def groups(species: dict[str, dict]) -> list[dict]:
    """[{id, codes, kind}] in GROUPS order: a label group takes the codes with that DGT label; a kind group the codes of
    that kind no label group took. Fails on a label the dictionary does not have once, or a code left over."""
    taken, out = set(), []
    for gid, rule in GROUPS:
        if "label" in rule:
            codes = [c for c, s in species.items() if s["label"] == rule["label"]]
            if len(codes) != 1:
                raise ValueError(f"{FILE}: DGT label {rule['label']!r} is on {len(codes)} codes")
            kind = species[codes[0]]["kind"]
        else:
            kind = rule["kind"]
            codes = [c for c, s in species.items() if s["kind"] == kind and c not in taken]
        taken |= set(codes)
        out.append({"id": gid, "codes": sorted(int(c) for c in codes), "kind": kind})
    if left := set(species) - taken:
        raise ValueError(f"{FILE}: species codes in no group: {sorted(left)}")
    return out


class Posts:
    """The named road posts, indexed by (normalised name, province, km): a point, or AMBIGUOUS."""

    AMBIGUOUS = "ambiguous"

    def __init__(self, posts: list[list], province_of):
        raw: dict[tuple, list] = defaultdict(list)
        self.outside = 0
        for name, km, lon, lat in posts:
            prov = province_of((lon, lat))
            if prov is None:
                self.outside += 1
                continue
            raw[(norm(name), prov, km)].append((lon, lat))
        self.at: dict[tuple, tuple | str] = {}
        self.roads: set[tuple] = set()
        for key, pts in raw.items():
            mean = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            far = any(flat_km(p, mean) > AMBIGUOUS_KM for p in pts)
            self.at[key] = self.AMBIGUOUS if far else (round(mean[0], 6), round(mean[1], 6))
            self.roads.add(key[:2])

    def place(self, road: str | None, prov: str, x: float) -> tuple[tuple | None, str | None]:
        """(lon/lat, None) for a crash at km `x` of `road` in province `prov`, or (None, reason)."""
        if not road:
            return None, "noroad"
        r = norm(road)
        if (r, prov) not in self.roads:
            return None, "noname"
        lo, hi = math.floor(x), math.ceil(x)
        a, b = self.at.get((r, prov, lo)), self.at.get((r, prov, hi))
        if isinstance(a, tuple) and isinstance(b, tuple):
            if lo == hi:
                return a, None
            if flat_km(a, b) > GAP_KM:  # consecutive posts this far apart: one of them is not where the km is
                return None, "gap"
            f = x - lo
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f), None
        ambiguous = False
        for _, k in sorted((abs(k - x), k) for k in range(lo - 1, hi + 2) if abs(k - x) <= NEAR_KM):
            p = self.at.get((r, prov, k))
            if isinstance(p, tuple):
                return p, None
            ambiguous |= p == self.AMBIGUOUS
        return None, "ambiguous" if ambiguous else "nopost"


def to_cell(grid: HexGrid, proj, allowed: list[int], lonlat, prefer: int) -> int:
    """The hex of a point: its own when it is land of a published province, else the nearest such hex within
    COAST_RINGS (preferring `prefer`, the crash's province); -1 when there is none or the inset hides the point.
    `allowed` is the owner list with the unpublished provinces' hexes as -1."""
    lon, lat = lonlat
    if proj.occluded(lon, lat):
        return -1
    x, y = proj(lon, lat)
    c = grid.cell_at(x, y)
    if c < 0:
        return -1
    if allowed[c] >= 0:
        return c
    return nearest_land(grid, allowed, c, x, y, prefer, COAST_RINGS)


def lens_texts(updated: str, retrieved: str) -> dict:
    jabali = HUNTED["jabali"]["name"]
    return {
        "description": tr(
            "Accidentes de tráfico con un animal implicado, según la DGT, en vías interurbanas en 2025, cada uno en su "
            "carretera y kilómetro. Cuenta los accidentes del hexágono con el animal, el mes y la hora que elijas en "
            "el panel.",
            "Traffic accidents involving an animal, per the DGT, on interurban roads in 2025, each at its road and km. "
            "It counts the hex's accidents for the animal, month and hour picked in the panel."),
        "note": tr(
            "Más accidentes no quiere decir más animales: también pesa el tráfico de la carretera. La DGT no publica "
            "Cataluña ni el País Vasco, ni las calles y travesías. Cada accidente se sitúa entre los hitos kilométricos "
            "del IGN de su carretera; los que no se pueden situar se cuentan en el panel. Lo que se caza en cada "
            "provincia está en el panel «Cazador y presa», que abre la lente «{lens}» del grupo Fauna.",
            "More accidents does not mean more animals: the road's traffic weighs too. The DGT publishes neither "
            "Catalonia nor the Basque Country, nor streets and town crossings. Each accident is placed between the "
            "IGN's kilometre posts of its road; those that cannot be placed are counted in the panel. What is hunted "
            "in each province is in the “Hunter and prey” panel, which the “{lens}” lens in the Wildlife group "
            "opens.").format(lens=jabali),
        "out_label": tr("La DGT no publica Cataluña ni el País Vasco",
                        "The DGT publishes neither Catalonia nor the Basque Country"),
        "credit": tr(
            "Fuentes: DGT, microdatos de accidentes con animales 2025, actualizados el {dgt}; hitos kilométricos de la "
            "Red de Transporte del IGN ({ign}), descargados el {got}; nombres de carretera de CartoCiudad ({cc}). "
            "Elaboración propia.",
            "Sources: DGT, microdata of accidents with animals 2025, updated {dgt}; kilometre posts of the IGN's "
            "transport network ({ign}), downloaded {got}; road names from CartoCiudad ({cc}). Our own work.").format(
            dgt=date_text(date.fromisoformat(updated)), got=date_text(date.fromisoformat(retrieved)), ign=IGN_CREDIT, cc=CARTOCIUDAD_CREDIT),
        "scope": tr(
            "Según la DGT, cada registro es «un accidente de tráfico en el que ha estado implicado un animal», con daños "
            "materiales o con alguna persona lesionada, en vías interurbanas: sin calles ni travesías, y sin Cataluña "
            "ni el País Vasco. La hora es la que consta en el parte.",
            "According to the DGT, each record is a traffic accident in which an animal was involved, with material "
            "damage or someone injured, on interurban roads: no streets or town crossings, and no Catalonia or Basque "
            "Country. The hour is the one written in the report."),
        "ramp": RAMP,
    }


def out_provinces(states: list[str]) -> set[int]:
    codes = {p for c in OUT_COMMUNITIES for p in COMMUNITIES[c][1]}
    return {k for k, code in enumerate(states) if code in codes}


def doc_of(dgt: dict, hitos: dict, world: dict, munis: hp.Municipalities, proj) -> dict:
    grid = HexGrid(**world["grid"])
    owner, states = world["owner"], world["states"]
    out_k = out_provinces(states)
    allowed = [-1 if o in out_k else o for o in owner]
    state_of = {code: k for k, code in enumerate(states)}
    posts = Posts(hitos["posts"], lambda p: (code := munis.locate(p)) and code[:2])
    sp_groups = groups(dgt["species"])
    group_of = {code: k for k, g in enumerate(sp_groups) for code in g["codes"]}
    col = {c: k for k, c in enumerate(dgt["columns"])}
    rows = []
    unplaced = Counter()
    by_prov: dict[int, Counter] = defaultdict(Counter)
    agreement = Counter()
    victims = {"crashes": 0, "dead30": 0, "hospital": 0, "light": 0}
    by_sp = {g["id"]: dict.fromkeys(victims, 0) for g in sp_groups}
    for r in dgt["rows"]:
        prov, road, km = r[col["prov"]], r[col["road"]], r[col["km"]]
        if prov not in state_of:
            raise ValueError(f"{FILE}: DGT province {prov} is not a province of the map")
        k = state_of[prov]
        if k in out_k:
            raise ValueError(f"{FILE}: a crash in province {prov}, which the DGT says it does not publish")
        point, why = posts.place(road, prov, km)
        cell = -1
        if point is not None:
            cell = to_cell(grid, proj, allowed, point, k)
            if cell < 0:
                why = "offland"
        if cell < 0:
            unplaced[why] += 1
            by_prov[k][why] += 1
        elif r[col["muni"]] and r[col["muni"]] in munis.shape:
            d = munis.outside_km(r[col["muni"]], point)
            agreement["with_muni"] += 1
            agreement["inside" if d == 0 else "within2" if d <= 2 else "within5" if d <= 5 else "beyond5"] += 1
        sp = sp_groups[group_of[r[col["sp"]]]]["id"]
        if r[col["victims"]]:
            for v in (victims, by_sp[sp]):
                v["crashes"] += 1
                v["dead30"] += r[col["dead30"]]
                v["hospital"] += r[col["hospital"]]
                v["light"] += r[col["light"]]
        rows.append((k, road or "", km, cell, group_of[r[col["sp"]]], r[col["month"]], r[col["minute"]] // 60))
    rows.sort(key=lambda x: (x[0], x[1], x[2]))
    roads = sorted({x[1] for x in rows if x[1]})
    road_ix = {name: i for i, name in enumerate(roads)}
    crashes = {
        "prov": [x[0] for x in rows], "cell": [x[3] for x in rows], "sp": [x[4] for x in rows],
        "month": [x[5] for x in rows], "hour": [x[6] for x in rows],
        "road": [road_ix[x[1]] if x[1] else -1 for x in rows], "km": [math.floor(x[2]) for x in rows],
    }
    out_cells = [i for i, o in enumerate(owner) if o in out_k]
    provinces = [None if k in out_k else {"unplaced": {w: by_prov[k][w] for w in REASONS if by_prov[k][w]}}
                 for k in range(len(states))]
    return {
        "version": VERSION, "year": dgt["year"],
        "updated": {DGT: dgt["updated"], IGN: hitos["retrieved"]},
        "species": sp_groups, "roads": roads, "crashes": crashes,
        "unplaced": {w: unplaced[w] for w in REASONS},
        "provinces": provinces, "victims": {**victims, "by_sp": by_sp},
        "agreement": {k: agreement[k] for k in ("with_muni", "inside", "within2", "within5", "beyond5")},
        "posts": {"named_roads": hitos["named_roads"], "unnamed_roads": hitos["unnamed_roads"],
                  "unasked_roads": hitos["unasked_roads"], "outside_spain": posts.outside},
        "out_cells": out_cells,
        "lens": lens_texts(dgt["updated"], hitos["retrieved"]),
    }


def build() -> None:
    world = load_interim("_world")
    dgt, hitos = load_interim(DGT), load_interim(IGN)
    munis = hp.Municipalities(load_interim("siane")["municipalities"])
    doc = doc_of(dgt, hitos, world, munis, active().world_projection(world))
    n = len(doc["crashes"]["cell"])
    placed = sum(c >= 0 for c in doc["crashes"]["cell"])
    print(f"    {n} crashes, {placed} placed ({placed / n:.1%}); unplaced {doc['unplaced']}; "
          f"agreement {doc['agreement']}")
    write_web(PRODUCES[0], doc)


def problems(doc: dict, total: int | None, owner: list[int] | None, neighbours: dict | None,
             out_k: set[int] | None, gz_bytes: int) -> list[str]:
    """What is wrong with the file (A392); `total` the source's rows, `owner`, `neighbours` and `out_k` from the world
    (None when unknown: those rules are skipped)."""
    bad = []
    cr = doc.get("crashes", {})
    n = len(cr.get("cell", []))
    if any(len(v) != n for v in cr.values()):
        bad.append("crash columns of different lengths")
    if total is not None and n != total:
        bad.append(f"{n} crashes, the source has {total}")
    counts = Counter(cr.get("sp", []))
    if sum(counts.values()) != n or set(counts) - set(range(len(doc.get("species", [])))):
        bad.append("species do not add up to the total")
    placed = [k for k, c in enumerate(cr.get("cell", [])) if c >= 0]
    if n and len(placed) / n < MIN_PLACED:
        bad.append(f"placed {len(placed) / n:.1%}, under {MIN_PLACED:.0%}")
    if sum(doc.get("unplaced", {}).values()) != n - len(placed):
        bad.append("unplaced reasons do not add up")
    a = doc.get("agreement", {})
    if a.get("with_muni") and (a["inside"] + a["within2"]) / a["with_muni"] < MIN_AGREEMENT:
        bad.append(f"municipal agreement {(a['inside'] + a['within2']) / a['with_muni']:.1%}, under {MIN_AGREEMENT:.0%}")
    if owner is not None:
        size = len(owner)
        if any(not -1 <= c < size for c in cr.get("cell", [])):
            bad.append("a cell index out of range")
        else:
            far = [k for k in placed if owner[cr["cell"][k]] != cr["prov"][k]
                   and owner[cr["cell"][k]] not in (neighbours or {}).get(cr["prov"][k], set())]
            if far:
                bad.append(f"{len(far)} crashes placed outside their province and its neighbours")
            if out_k and any(owner[cr["cell"][k]] in out_k for k in placed):
                bad.append("a crash placed in Cataluña or the País Vasco")
    if gz_bytes > GZIP_BUDGET:
        bad.append(f"{gz_bytes / 1e3:.0f} kB gzipped, over {GZIP_BUDGET / 1e3:.0f} kB")
    return bad


def check(web_dir) -> list[tuple[str, str]]:
    """The rules of `problems`, the English overlay; NOTEs for the unplaced crashes by reason and province, the unnamed
    roads and the file's size."""
    web_dir = Path(web_dir)
    path = web_dir / PRODUCES[0]
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{path.name}: missing (the animal crashes lens is off)")] if is_es else []
    body = path.read_bytes()
    doc = json.loads(body)
    gz = len(gzip.compress(body))
    out = []
    try:
        total = len(load_interim(DGT)["rows"])
    except FileNotFoundError:
        total = None
        out.append(("NOTE", f"{path.name}: no {DGT} interim; the source's total not checked"))
    world = json.loads((web_dir / "world.json").read_text())
    owner = world["owner"]
    grid = HexGrid(**world["grid"])
    states = [s["fips"] for s in world["states"]]
    bad = problems(doc, total, owner, land_neighbours(grid, owner), out_provinces(states), gz)
    if not (web_dir / path.name.replace(".json", ".en.json")).exists():
        bad.append("no English overlay")
    names = [s["name"] for s in world["states"]]
    per = [f"{names[k]} {sum(p['unplaced'].values())}" for k, p in enumerate(doc.get("provinces", []))
           if p and p["unplaced"]]
    out.append(("NOTE", f"{path.name}: unplaced {doc.get('unplaced')}; by province: {', '.join(per)}"))
    p = doc.get("posts", {})
    out.append(("NOTE", f"{path.name}: {p.get('unnamed_roads')} roads without a name, {p.get('unasked_roads')} not "
                        f"asked; {len(body) / 1e3:.0f} kB, {gz / 1e3:.0f} kB gzipped"))
    if bad:
        return out + [("FAIL", f"{path.name}: " + "; ".join(bad[:8]))]
    cr = doc["crashes"]
    placed = sum(c >= 0 for c in cr["cell"])
    a = doc["agreement"]
    return out + [("PASS", f"{path.name}: {len(cr['cell'])} crashes, {placed} placed ({placed / len(cr['cell']):.1%}), "
                           f"municipal agreement {(a['inside'] + a['within2']) / max(1, a['with_muni']):.1%}")]

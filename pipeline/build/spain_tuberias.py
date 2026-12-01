"""Gas and oil pipelines of Spain (`tuberias.json`, loaded when the map switch turns on): the OpenStreetMap pipelines
on hex links, the seven LNG terminals and the six international gas connections with the firm technical capacity
Enagás GTS declares to ENTSOG, and how much of the declared network OpenStreetMap holds (DECISIONS E287, E288).

* **Links**: each way is sampled and snapped to links between neighbouring hexes with the rule of the map's roads and
  rail (infrastructure.sample_cells and links_of). A link with an end on foreign land is dropped; a link with both ends
  at sea is kept only for a way OSM tags location=underwater (Denia-Ibiza-Mallorca, Medgaz, the Maghreb pipeline, the
  Poseidón branch); every other link has at least one end on Spanish land. One link per pair of hexes and kind (gas,
  oil); it takes the line (name, operator, diameter, pressure, usage) that runs on it most, and is `sea` when only
  underwater ways run on it.
* **Terminals**: the Wikidata items of TERMINALS, at their position, with the ENTSOG LNG entry point of each. A new or
  missing item stops the build: the table says which ENTSOG point each one is.
* **Connections**: the border and landfall points of INTERCONNECTIONS, each at the first vertex on Spanish land walking
  inland from the border end of a cited OSM way (and on along the way that continues it, where the cited one lies in
  hexes the map gives to France or Portugal). ENTSOG publishes the capacity of Irún and Larrau only for
  VIP Pirineos, and of Tui and Badajoz only for VIP Ibérico.
* **Coverage**: the km of the simplified OSM lines by kind, on Spanish land or at sea (by the hex of each segment's
  midpoint; segments abroad are left out), against the totals Enagás GTS and the CNMC publish (REFERENCES).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.csa import km
from ..core.hexgrid import HexGrid
from ..core.lang import Text, pct, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from .infrastructure import links_of, sample_cells
from .spain_wonders import Placer

REQUIRES = ["_world", "osm_tuberias", "entsog_capacidad", "wikidata_gnl", "world.json", "cities.json"]
PRODUCES = ["tuberias.json"]
COUNTRIES = ("es",)

KINDS = ("gas", "oil")
FOREIGN, SEA = -2, -1  # world.json owner codes
MAX_HOPS = 4  # ways followed inland from a connection's border way (border_vertex)
REACH_RINGS = 1  # a terminal or connection is reached when an OSM link ends in its hex or a neighbour

# Wikidata item → (ENTSOG LNG entry point, place).
TERMINALS = {
    "Q30972300": ("LNG-00012", "Barcelona"),
    "Q30972283": ("LNG-00018", "Huelva"),
    "Q30972280": ("LNG-00022", "Cartagena"),
    "Q8239907": ("LNG-00013", "Bilbao"),
    "Q30972281": ("LNG-00023", "Sagunto"),
    "Q30972301": ("LNG-00021", "Mugardos"),
    "Q30972257": ("LNG-00016", "El Musel"),
}
# ENTSOG interconnection point → (place, OSM way that reaches it, (lon, lat) of the way's end at the border or the
# coast, the virtual point ENTSOG publishes its capacity under or None).
INTERCONNECTIONS = {
    "ITP-00033": ("Irún", 289067701, (-1.7752, 43.3334), "ITP-00304"),
    "ITP-00018": ("Larrau", 287383500, (-0.9772, 43.0273), "ITP-00304"),
    "ITP-00052": ("Tui", 318214412, (-8.6324, 42.0560), "ITP-00286"),
    "ITP-00064": ("Badajoz", 1258797681, (-7.0246, 38.9345), "ITP-00286"),
    "ITP-00082": ("Tarifa", 264885392, (-5.8390, 36.1233), None),
    "ITP-00048": ("Almería", 297347690, (-2.3508, 36.8398), None),
}
VIPS = {"ITP-00304": "VIP Pirineos", "ITP-00286": "VIP Ibérico"}
# The published totals the OSM lengths are compared with (cited, not downloaded).
GAS_REPORT = (tr("Enagás GTS, The Spanish Gas System 2025 Report, pág. 38",
                 "Enagás GTS, The Spanish Gas System 2025 Report, p. 38"),
              "https://www.enagas.es/content/dam/enagas/en/files/enagas-communication-room/publications/"
              "informe-sistema-gasista/2025-spanish-gas-system-report.pdf")
OIL_RELEASE = (tr("CNMC, nota de prensa del 28-7-2026 sobre la actividad de Exolum en 2025",
                  "CNMC, press release of 28-7-2026 on Exolum's activity in 2025"),
               "https://www.cnmc.es/sites/default/files/editor_contenidos/Notas%20de%20prensa/2026/"
               "20260728_NP_INF_Actividad_Exolum_2025.pdf")
GAS_TOTAL_KM, GAS_PRIMARY_KM, OIL_EXOLUM_KM = 13361, 11369, 4000
EXOLUM = re.compile(r"\b(exolum|clh)\b", re.I)  # CLH is Exolum's former name


# ------------------------------------------------------------------ tags


def pressure_bar(tag: str | None) -> float | None:
    """OSM's pressure tag in bar ('80', '49.5', '80 bar'), or None for anything else."""
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(?:bar)?\s*", str(tag or ""))
    return float(m.group(1).replace(",", ".")) if m else None


MIN_DIAMETER_MM = 25  # a bare diameter under this is no pipeline's in mm: a slip or inches without the unit (way 285922589: '1')


def diameter(tag: str | None) -> str | None:
    """OSM's diameter tag as written, or None when it is a bare number under MIN_DIAMETER_MM."""
    s = str(tag or "").strip()
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:mm)?", s)
    if m and float(m.group(1).replace(",", ".")) < MIN_DIAMETER_MM:
        return None
    return s or None


def line_of(tags: dict) -> tuple | None:
    """(name, operator, diameter, pressure in bar, transmission) of a way, or None when it has none of them."""
    clean = lambda k: (str(tags[k]).strip() or None) if k in tags else None
    line = (clean("name"), clean("operator"), diameter(tags.get("diameter")), pressure_bar(tags.get("pressure")),
            tags.get("usage") == "transmission")
    return line if any(line) else None


def underwater(way: dict) -> bool:
    return way["tags"].get("location") == "underwater"


# ------------------------------------------------------------------ links


def way_links(grid: HexGrid, proj, owner: list[int], way: dict) -> list[tuple[int, int]]:
    """The hex links (a < b) of one way, in order with repeats: none with an end on foreign land, and links with both
    ends at sea only for an underwater way."""
    pts = [proj(lon, lat) for lon, lat in way["line"]]
    sea_ok = underwater(way)
    out = []
    for run in sample_cells(grid, pts):
        for a, b in links_of(grid, run):
            if owner[a] == FOREIGN or owner[b] == FOREIGN:
                continue
            if owner[a] < 0 and owner[b] < 0 and not sea_ok:
                continue
            out.append((a, b))
    return out


def build_links(grid: HexGrid, proj, owner: list[int], ways: list[dict]) -> tuple[list[list], list[tuple]]:
    """(links [[a, b, kind, line, sea]], lines [(name, operator, diameter, pressure, transmission)]). A link's line is
    the one with the most samples on it (ties: the named one, then the first in sort order); `sea` is 1 when every way
    on it is underwater."""
    count: dict[tuple, Counter] = defaultdict(Counter)
    dry: dict[tuple, bool] = defaultdict(bool)
    for w in ways:
        line, kind = line_of(w["tags"]), KINDS.index(w["kind"])
        for a, b in way_links(grid, proj, owner, w):
            count[(a, b, kind)][line] += 1
            dry[(a, b, kind)] |= not underwater(w)
    named = lambda ln: ln is not None and ln[0] is not None
    chosen = {k: min(c.items(), key=lambda lc: (-lc[1], not named(lc[0]), lc[0] is None, _line_key(lc[0])))[0]
              for k, c in count.items()}
    lines = sorted({ln for ln in chosen.values() if ln is not None}, key=_line_key)
    index = {ln: i for i, ln in enumerate(lines)}
    links = [[a, b, kind, index.get(chosen[(a, b, kind)]), 0 if dry[(a, b, kind)] else 1]
             for a, b, kind in sorted(count)]
    return links, lines


def _line_key(line: tuple | None) -> tuple:
    return tuple("" if v is None else str(v) for v in line or ())


# ------------------------------------------------------------------ sites


def capacities(rows: list[dict]) -> dict[str, dict[str, dict]]:
    """{point: {direction: row}} of the ENTSOG rows."""
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in rows:
        out[r["point"]][r["direction"]] = r
    return out


def build_terminals(placer: Placer, wikidata: list[dict], cap: dict) -> list[dict]:
    found = {t["qid"]: t for t in wikidata}
    missing, extra = sorted(set(TERMINALS) - set(found)), sorted(set(found) - set(TERMINALS))
    if missing or extra:
        raise ValueError(f"wikidata_gnl: terminals missing {missing}, unexpected {extra}: update TERMINALS")
    out = []
    for q, (point, place) in TERMINALS.items():
        t = found[q]
        if t["lon"] is None:
            raise ValueError(f"wikidata_gnl: {q} ({place}) has no coordinates")
        at = placer.place(t["lon"], t["lat"], unique=False)
        row = cap.get(point, {}).get("entry")
        out.append({"id": point, "name": tr(f"Planta de regasificación de {place}", f"{place} LNG terminal"),
                    "wikidata": q, "cell": at["cell"], "x": at["x"], "y": at["y"],
                    "gwh_d": row["gwh_d"] if row else None, "since": row["since"] if row else None,
                    "until": row.get("until") if row else None})
    return out


def border_vertex(grid: HexGrid, proj, owner: list[int], ways: list[dict], way: int, border: tuple[float, float]):
    """The first vertex on Spanish land walking inland from the end of `way` nearest `border` (lon, lat), as
    (x, y, cell). Where the whole way lies in hexes the map gives to France or Portugal (Larrau, Badajoz), the walk goes
    on along the way that continues it from its inland end (sharing that vertex), up to MAX_HOPS ways; None if
    none reaches Spanish land."""
    by_id = {w["osm"]: w for w in ways}
    at_vertex = defaultdict(list)
    for w in ways:
        for end in (w["line"][0], w["line"][-1]):
            at_vertex[tuple(end)].append(w)
    line = by_id[way]["line"]
    pts = line[::-1] if km(tuple(line[-1]), border) <= km(tuple(line[0]), border) else line
    seen = {way}
    for _ in range(MAX_HOPS):
        for lon, lat in pts:
            x, y = proj(lon, lat)
            c = grid.cell_at(x, y)
            if c >= 0 and owner[c] >= 0:
                return x, y, c
        inland = tuple(pts[-1])
        nxt = next((w for w in at_vertex[inland] if w["osm"] not in seen and w["kind"] == by_id[way]["kind"]), None)
        if nxt is None:
            return None
        seen.add(nxt["osm"])
        pts = nxt["line"] if tuple(nxt["line"][0]) == inland else nxt["line"][::-1]
    return None


def build_interconnections(grid: HexGrid, proj, owner: list[int], ways: list[dict], cap: dict) -> list[dict]:
    by_id = {w["osm"]: w for w in ways}
    members = defaultdict(list)
    for point, (*_, vip) in INTERCONNECTIONS.items():
        if vip:
            members[vip].append(point)
    out = []
    for point, (place, way, border, vip) in INTERCONNECTIONS.items():
        if way not in by_id:
            raise ValueError(f"osm_tuberias: way {way} of the {place} connection ({point}) is not in the download: "
                             "update INTERCONNECTIONS")
        at = border_vertex(grid, proj, owner, ways, way, border)
        if at is None:
            raise ValueError(f"osm_tuberias: way {way} of the {place} connection leads to no vertex on Spanish land")
        x, y, cell = at
        own = cap.get(point, {})
        rows = own or (cap.get(vip, {}) if vip else {})
        out.append({"id": point, "name": tr(f"Conexión internacional de {place}", f"{place} interconnection"),
                    "place": place, "osm": way,
                    "vip": {"id": vip, "name": VIPS[vip], "with": [p for p in members[vip] if p != point]}
                    if vip and not own else None,
                    "cell": cell, "x": round(x, 1), "y": round(y, 1),
                    "entry_gwh_d": rows["entry"]["gwh_d"] if "entry" in rows else None,
                    "exit_gwh_d": rows["exit"]["gwh_d"] if "exit" in rows else None,
                    **{f"{d}_{k}": rows[d].get(k) if d in rows else None
                       for d in ("entry", "exit") for k in ("since", "until")}})
    return out


def reached(grid: HexGrid, links: list[list], cell: int, kind: int = 0) -> bool:
    ends = {c for a, b, k, *_ in links if k == kind for c in (a, b)}
    ring = {cell}
    for _ in range(REACH_RINGS):
        ring |= {n for c in ring for n in grid.neighbours(c)}
    return bool(ring & ends)


# ------------------------------------------------------------------ coverage


def lengths(grid: HexGrid, proj, owner: list[int], ways: list[dict]) -> dict[str, float]:
    """km of the simplified lines: {gas_land, gas_sea, oil_land, oil_sea, oil_exolum_land, gas_transmission_land,
    oil_transmission_land, abroad}, each segment by the hex of its midpoint. Abroad: on foreign land or off the map.
    Sea: an underwater way off Spanish land. Land: the rest (a line along the shore may cross a sea hex)."""
    out = Counter()
    for w in ways:
        exolum = bool(EXOLUM.search(w["tags"].get("operator", "")))
        for p, q in zip(w["line"], w["line"][1:]):
            c = grid.cell_at(*proj((p[0] + q[0]) / 2, (p[1] + q[1]) / 2))
            d = km(tuple(p), tuple(q))
            if c >= 0 and owner[c] >= 0:
                where = "land"
            elif underwater(w):
                where = "sea"
            elif c < 0 or owner[c] == FOREIGN:
                out["abroad"] += d
                continue
            else:
                where = "land"
            out[f"{w['kind']}_{where}"] += d
            if where == "land" and exolum:
                out["oil_exolum_land"] += d
            if where == "land" and w["tags"].get("usage") == "transmission":
                out[f"{w['kind']}_transmission_land"] += d
    return {k: round(out[k]) for k in ("gas_land", "gas_sea", "oil_land", "oil_sea", "oil_exolum_land",
                                       "gas_transmission_land", "oil_transmission_land", "abroad")}


def references() -> list[dict]:
    return [
        {"what": tr("Gasoductos de transporte primario y secundario a finales de 2025",
                    "Primary and secondary gas transmission pipelines at the end of 2025"),
         "km": GAS_TOTAL_KM, "source": GAS_REPORT[0], "url": GAS_REPORT[1]},
        {"what": tr("Gasoductos de transporte primario a finales de 2025",
                    "Primary gas transmission pipelines at the end of 2025"),
         "km": GAS_PRIMARY_KM, "source": GAS_REPORT[0], "url": GAS_REPORT[1]},
        {"what": tr("Red de oleoductos de Exolum, «más de 4.000 kilómetros»",
                    "Exolum's oil pipeline network, “more than 4,000 kilometres”"),
         "km": OIL_EXOLUM_KM, "source": OIL_RELEASE[0], "url": OIL_RELEASE[1]},
    ]


# ------------------------------------------------------------------ texts


def texts(cov: dict, n_terminals: int, n_ips: int) -> dict[str, Text]:
    gas_share = cov["gas_land_km"] / GAS_TOTAL_KM
    oil_share = cov["oil_exolum_land_km"] / OIL_EXOLUM_KM
    short = max(0, GAS_TOTAL_KM - cov["gas_land_km"])
    nums = dict(gas=cov["gas_land_km"], total=GAS_TOTAL_KM, primary=GAS_PRIMARY_KM, short=short,
                trans=cov["gas_transmission_land_km"], oil=cov["oil_land_km"], exolum=cov["oil_exolum_land_km"],
                oilref=OIL_EXOLUM_KM, terms=cov["terminals_reached"], nterms=n_terminals,
                ips=cov["interconnections_reached"], nips=n_ips)
    pcts = {lang: (pct(gas_share, 0, lang), pct(short / GAS_TOTAL_KM, 0, lang), pct(oil_share, 0, lang))
            for lang in ("es", "en")}
    coverage = tr(
        "OpenStreetMap tiene {gas} km de gasoductos en tierra; Enagás GTS declara {total} km de gasoductos de transporte "
        "a finales de 2025, {primary} de ellos de transporte primario. OSM tiene, pues, como mucho el GASPCT de esa longitud: "
        "en OSM entran también algunas redes de distribución y privadas (solo {trans} km llevan "
        "usage=transmission), así que le faltan al menos {short} km (el SHORTPCT o más). No se sabe dónde: para eso haría falta "
        "el trazado oficial del IGN, que solo se descarga a mano. Oleoductos: {oil} km en OSM, {exolum} de ellos de "
        "Exolum, frente a los más de {oilref} km de su red que cita la CNMC (como mucho el OILPCT). OSM llega a "
        "{terms} de las {nterms} plantas de regasificación y a {ips} de las {nips} conexiones internacionales.",
        "OpenStreetMap has {gas} km of gas pipelines on land; Enagás GTS declares {total} km of gas transmission "
        "pipelines at the end of 2025, {primary} of them primary transmission. OSM thus holds at most GASPCT of that length: "
        "OSM also has some distribution and private lines (only {trans} km carry usage=transmission), so it lacks at "
        "least {short} km (SHORTPCT or more). Where is not known: that needs the IGN's official geometry, "
        "which can only be downloaded by hand. Oil: {oil} km in OSM, {exolum} of them Exolum's, against the more than "
        "{oilref} km of its network the CNMC cites (OILPCT at most). OSM reaches {terms} of the {nterms} LNG terminals "
        "and {ips} of the {nips} international connections.").format(**nums)
    coverage = coverage.map(lambda s, lang: s.replace("GASPCT", pcts[lang][0]).replace("SHORTPCT", pcts[lang][1])
                            .replace("OILPCT", pcts[lang][2]))
    return {
        "pipes": tr(
            "Las tuberías de gas y de petróleo y sus derivados que OpenStreetMap tiene en España (man_made=pipeline con "
            "substance de gas o de petróleo), pasadas a enlaces entre hexágonos con la regla de las carreteras y el tren "
            "del mapa. Un tramo que acaba en tierra extranjera no se dibuja; uno en el mar solo si OSM lo marca como "
            "submarino (location=underwater), y entonces va a trazos, también fuera de aguas españolas: Medgaz llega a la "
            "costa de Argelia y el gasoducto del Magreb a la de Marruecos. Nombre, operador, diámetro y presión son los que "
            "ponen los voluntarios de OSM, cuando los ponen.",
            "The gas, oil and oil-product pipelines OpenStreetMap has in Spain (man_made=pipeline with a gas or oil "
            "substance), snapped to links between hexes with the rule of the map's roads and rail. A stretch that ends "
            "on foreign land is not drawn; one at sea only when OSM tags it as submarine (location=underwater), and "
            "then it is dashed, outside Spanish waters too: Medgaz reaches the coast of Algeria and the Maghreb pipeline "
            "that of Morocco. Name, operator, diameter and pressure are those OSM's volunteers write, when they do."),
        "capacity": tr(
            "Ninguna fuente abierta publica la capacidad de cada gasoducto u oleoducto, así que las tuberías no llevan "
            "cifra. Las plantas de regasificación y las conexiones internacionales llevan la capacidad técnica firme "
            "que Enagás GTS declara a ENTSOG para un día: la que ofrece, no el gas que pasa. ENTSOG da la de Irún y "
            "Larrau juntas, como VIP Pirineos, y la de Tui y Badajoz juntas, como VIP Ibérico.",
            "No open source publishes the capacity of each gas or oil pipeline, so the pipes carry no figure. The LNG "
            "terminals and the international connections carry the firm technical capacity Enagás GTS declares to "
            "ENTSOG for one day: what it offers, not the gas that flows. ENTSOG gives Irún and Larrau together, as VIP "
            "Pirineos, and Tui and Badajoz together, as VIP Ibérico."),
        "coverage": coverage,
    }


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    proj = active().world_projection(world)
    osm_p, cap_p, gnl_p = (load_interim_payload(n) for n in ("osm_tuberias", "entsog_capacidad", "wikidata_gnl"))
    ways = osm_p["data"]["ways"]
    links, lines = build_links(grid, proj, owner, ways)
    cap = capacities(cap_p["data"]["rows"])
    terminals = build_terminals(Placer(world), gnl_p["data"]["terminals"], cap)
    ips = build_interconnections(grid, proj, owner, ways, cap)
    km_ = lengths(grid, proj, owner, ways)
    cov = {f"{k}_km": v for k, v in km_.items() if k != "abroad"}
    cov["terminals_reached"] = sum(reached(grid, links, t["cell"]) for t in terminals)
    cov["interconnections_reached"] = sum(reached(grid, links, i["cell"]) for i in ips)
    cov["reference"] = references()
    doc = {
        "version": 1,
        "vintage": {"pipes": osm_p["vintage"], "capacity": cap_p["vintage"], "terminals": gnl_p["vintage"]},
        "sources": ["osm_tuberias", "entsog_capacidad", "wikidata_gnl"],
        "rules": texts(cov, len(terminals), len(ips)),
        "kinds": list(KINDS),
        "lines": [{"name": n, "operator": o, "diameter": d, "pressure_bar": p, "transmission": t}
                  for n, o, d, p, t in lines],
        "links": links,
        "terminals": terminals,
        "interconnections": ips,
        "coverage": cov,
    }
    write_web("tuberias.json", doc)
    n_gas = sum(1 for l in links if l[2] == 0)
    print(f"    {len(ways)} ways → {n_gas} gas and {len(links) - n_gas} oil links ({sum(l[4] for l in links)} at sea), "
          f"{len(lines)} lines; km {km_}; terminals reached {cov['terminals_reached']}/{len(terminals)}, "
          f"connections {cov['interconnections_reached']}/{len(ips)}")


# ------------------------------------------------------------------ check


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "tuberias.json"
    if not path.exists():
        return [("NOTE", "tuberias.json not built (optional; run: build spain_tuberias --country es)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in ("version", "links", "lines", "terminals", "interconnections", "coverage") if k not in doc]
    if missing:
        return [("FAIL", f"tuberias.json lacks {missing}")]
    wpath = Path(web_dir) / "world.json"
    if not wpath.exists():
        return [("NOTE", "tuberias.json: world.json unavailable, cell checks skipped")]
    world = json.loads(wpath.read_text(encoding="utf-8"))
    g = world["grid"]
    grid, owner = HexGrid(g["radius"], g["cols"], g["rows"]), world["owner"]
    n, nlines = grid.size, len(doc["lines"])
    out = []

    def bad(link):
        if not isinstance(link, list) or len(link) != 5:
            return "shape"
        a, b, kind, line, sea = link
        if not (isinstance(a, int) and isinstance(b, int) and 0 <= a < b < n):
            return "order/range"
        if b not in grid.neighbours(a):
            return "not neighbours"
        if owner[a] == FOREIGN or owner[b] == FOREIGN:
            return "foreign end"
        if owner[a] < 0 and owner[b] < 0 and sea != 1:
            return "at sea but not underwater"
        if kind not in (0, 1) or sea not in (0, 1) or not (line is None or (isinstance(line, int) and 0 <= line < nlines)):
            return "kind/line/sea"
        return None

    probs = [(l, why) for l in doc["links"] if (why := bad(l))]
    keys = [tuple(l[:3]) for l in doc["links"] if isinstance(l, list)]
    dup = len(keys) - len(set(keys))
    if probs or dup:
        out.append(("FAIL", f"tuberias.json links: {len(probs)} bad (e.g. {probs[:2]}), {dup} duplicates"))
    off = [s["id"] for s in doc["terminals"] + doc["interconnections"]
           if not (isinstance(s.get("cell"), int) and 0 <= s["cell"] < n and owner[s["cell"]] >= 0)]
    if off:
        out.append(("FAIL", f"tuberias.json: sites off Spanish land: {off}"))
    if not any(lv == "FAIL" for lv, _ in out):
        gas = sum(1 for l in doc["links"] if l[2] == 0)
        out.append(("PASS", f"tuberias.json: {gas} gas and {len(doc['links']) - gas} oil links, {nlines} lines, "
                            f"{len(doc['terminals'])} LNG terminals, {len(doc['interconnections'])} connections"))
    gas_links = [l for l in doc["links"] if l[2] == 0]
    for key in ("terminals", "interconnections"):
        lost = [s["id"] for s in doc[key] if not reached(grid, gas_links, s["cell"])]
        if lost:
            out.append(("WARN", f"tuberias.json: no OSM gas line within {REACH_RINGS} hex of {key} {lost}"))
        no_cap = [s["id"] for s in doc[key] if s.get("gwh_d", s.get("entry_gwh_d")) is None]
        if no_cap:
            out.append(("WARN", f"tuberias.json: {key} without ENTSOG capacity: {no_cap}"))
    c = doc["coverage"]
    out.append(("NOTE", f"tuberias.json gas: {c['gas_land_km']} km on land in OSM (at most {c['gas_land_km'] / GAS_TOTAL_KM:.0%} of "
                        f"the {GAS_TOTAL_KM} km Enagás GTS declares, {c['gas_land_km'] / GAS_PRIMARY_KM:.0%} of its "
                        f"{GAS_PRIMARY_KM} km primary; {c['gas_transmission_land_km']} km tagged transmission), "
                        f"{c['gas_sea_km']} km submarine, foreign waters included"))
    out.append(("NOTE", f"tuberias.json oil: {c['oil_land_km']} km on land in OSM, {c['oil_exolum_land_km']} km Exolum's "
                        f"({c['oil_exolum_land_km'] / OIL_EXOLUM_KM:.0%} of the >{OIL_EXOLUM_KM} km the CNMC cites)"))
    out.append(("NOTE", f"tuberias.json is {path.stat().st_size / 1e3:.0f} kB (loaded when the switch turns on)"))
    return out

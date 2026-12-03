"""The Camino Francés stage by stage: the 33 main stages of the FEAACS "Rutas de Caminos de Santiago 2020-2026", from
Saint Jean Pied de Port to Santiago de Compostela, for the game's Camino tab (pipeline/build/spain_camino.py,
web/js/ext/game/camino.js; DECISIONS E405-E408, F156).

The CNIG publishes the routes as a zipped shapefile (CAMINODESANTIAGO_CSFFR.ZIP), but its download button asks for a
reCAPTCHA v3 token. IGN's Camino de Santiago WMS serves the same FEAACS stages, CC BY 4.0, and its GeoServer answers a
GetMap in GeoJSON (`application/json;type=geojson`, a format the capabilities advertise). The request is pinned: the
layer `camino_frances`, CRS:84, the box lon -9..0, lat 42..43.5 and WIDTH=8192, about 100 m a pixel. GeoServer
generalises lines to the image's resolution, so the geometry is good for 10 km hexes and nothing finer: every stage's km
are the source's `longitud_etapa`, never measured on the line.

What is kept (E405): the main stages (an `id_etapa` ending in "a") of ES01a (Navarra, Saint Jean to Puente la Reina) and
ES01c (Puente la Reina to Santiago). The b/c/d variants and the Aragonese branch (ES01b) are left out. The processing
stops when the route breaks: not 33 stages, a stage whose ends are both more than MAX_GAP_KM from the previous stage's
end, a road whose stage km do not add up to its `longitud_camino`, or a stage name that does not split into a start and
an end at exactly one hyphen outside parentheses. Each stage is oriented by chaining (33a comes reversed). Names are
kept as the source writes them (17a ends at «El Burgo Ranero», 18a starts at «El Burgo Raneros»).

One more quirk, handled by rule and not by stage id: 33a's line (read on 2026-12-03) runs from Santiago to Pedrouzo and
then back over itself for about 9.5 km. A stage whose ends are both too far from the previous stage's end, but which
passes through it and then retraces its own way (every point of the shorter side within RETRACE_KM of the other side's segments),
is cut there and keeps the longer side (`untangled`), and is flagged `retraced`. Its `longitud_etapa` (30.28 km) is
kept as the federation gives it; the line measured with the retrace is 28.9 km at this resolution and 19.4 km without
it, which the build says in the stage's fold (E405).
"""

from __future__ import annotations

import json
import math

from ...core.fetch import read_manifest
from ...core.geo import geojson_lines, haversine_km
from ...core.source import Source, SourceInfo

URL = ("https://www.ign.es/wms-inspire/camino-santiago?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=camino_frances"
       "&STYLES=&CRS=CRS:84&BBOX=-9,42,0,43.5&WIDTH=8192&HEIGHT=1365&FORMAT=application/json;type=geojson")
FILE = "camino_frances.geojson"
ROUTE = "ES01"
ROADS = ("ES01a", "ES01c")  # Navarra, then the rest of the Camino Francés
STAGES = 33
MAX_GAP_KM = 0.5  # one stage's start may lie this far from the previous stage's end
KM_TOLERANCE = 0.01
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")  # the vintage is written in English, as the other sources' (texts_es.vintage translates it)
RETRACE_KM = 0.2  # a point this near the rest of the line is on the same way


def split_name(name: str) -> tuple[str, str]:
    """«Pedrouzo (Arca-O Pino)-Santiago de Compostela» → (start, end), at the one hyphen outside parentheses."""
    depth, cuts = 0, []
    for k, ch in enumerate(name):
        depth += ch == "("
        depth -= ch == ")"
        if ch == "-" and depth == 0:
            cuts.append(k)
    if len(cuts) != 1:
        raise RuntimeError(f"stage name {name!r}: {len(cuts)} top-level hyphens, not one")
    return name[:cuts[0]].strip(), name[cuts[0] + 1:].strip()


def _joined(geom: dict) -> list[tuple[float, float]]:
    """A stage's line as one list of points: the parts of a MultiLineString chained end to start, each part turned
    where that brings its start nearer the line so far."""
    parts = [p for p in geojson_lines(geom) if p]
    if not parts:
        raise RuntimeError("a stage with no line")
    line = list(parts[0])
    for p in parts[1:]:
        if haversine_km(line[-1], p[-1]) < haversine_km(line[-1], p[0]):
            p = p[::-1]
        line += p[1:] if p[0] == line[-1] else p
    return line


def _near_line(pt, line) -> float:
    """km from a point to the nearest segment of a line (equirectangular about the point: these are metres apart)."""
    kx, ky = 111.32 * math.cos(math.radians(pt[1])), 110.57
    xy = [((x - pt[0]) * kx, (y - pt[1]) * ky) for x, y in line]
    best = math.hypot(*xy[0])
    for (x0, y0), (x1, y1) in zip(xy, xy[1:]):
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, -(x0 * dx + y0 * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
        best = min(best, math.hypot(x0 + t * dx, y0 + t * dy))
    return best


def untangled(line: list, end: tuple[float, float]) -> list | None:
    """A line that passes through `end` (a vertex within MAX_GAP_KM) and retraces itself from there: the longer side,
    starting at that vertex. None when the line does not pass there or the shorter side is no retrace."""
    k = min(range(len(line)), key=lambda i: haversine_km(line[i], end))
    if haversine_km(line[k], end) > MAX_GAP_KM or k in (0, len(line) - 1):
        return None
    before, after = line[:k + 1][::-1], line[k:]
    length = lambda part: sum(haversine_km(a, b) for a, b in zip(part, part[1:]))
    short, long_ = (before, after) if length(before) < length(after) else (after, before)
    if all(_near_line(pt, long_) <= RETRACE_KM for pt in short):
        return long_
    return None


def main_stages(features: list[dict], stages: int = STAGES) -> list[dict]:
    """The Camino Francés's main stages in order, oriented and checked (module docstring): [{id, from, to, km, url,
    retraced, line: [(lon, lat)…]}]."""
    picked = [f for f in features
              if f["properties"].get("id_agrupa") == ROUTE and f["properties"].get("id_camino") in ROADS
              and str(f["properties"].get("id_etapa", "")).endswith("a")]
    picked.sort(key=lambda f: (f["properties"]["id_camino"], f["properties"]["id_etapa"]))
    if len(picked) != stages:
        raise RuntimeError(f"{len(picked)} main stages of the Camino Francés, not {stages}")
    for road in ROADS:
        mine = [f["properties"] for f in picked if f["properties"]["id_camino"] == road]
        total = {round(float(p["longitud_camino"]), 2) for p in mine}
        if len(total) != 1:
            raise RuntimeError(f"{road}: its stages give different road lengths {sorted(total)}")
        added = sum(float(p["longitud_etapa"]) for p in mine)
        if abs(added - total.pop()) > KM_TOLERANCE:
            raise RuntimeError(f"{road}: the stages add up to {added:.2f} km, not its longitud_camino")
    out = []
    for f in picked:
        p = f["properties"]
        line, retraced = _joined(f["geometry"]), False
        if out:
            end = out[-1]["line"][-1]
            near, far = haversine_km(end, line[0]), haversine_km(end, line[-1])
            if far < near:
                line, near = line[::-1], far
            if near > MAX_GAP_KM and (fixed := untangled(line, end)):
                line, near, retraced = fixed, 0.0, True
            if near > MAX_GAP_KM:
                raise RuntimeError(f"{p['id_camino']}{p['id_etapa']}: starts {near:.2f} km from the previous stage's end")
        start, end_name = split_name(p["nombre_etapa"])
        out.append({"id": p["id_camino"] + p["id_etapa"], "from": start, "to": end_name,
                    "km": round(float(p["longitud_etapa"]), 2), "url": p.get("url_info"),
                    "retraced": retraced, "line": [[round(x, 5), round(y, 5)] for x, y in line]})
    if out:  # the first stage: its end must meet the second's start (a reversed first stage is turned here)
        first, second = out[0]["line"], out[1]["line"] if len(out) > 1 else None
        if second and haversine_km(first[0], second[0]) < haversine_km(first[-1], second[0]):
            out[0]["line"] = first[::-1]
    return out


class CaminosSantiago(Source):
    info = SourceInfo(
        id="caminos_santiago",
        title="Camino de Santiago: the Camino Francés stage by stage",
        publisher="FEAACS, served by IGN (Camino de Santiago WMS)",
        homepage="https://centrodedescargas.cnig.es/CentroDescargas/camino-santiago",
        license="CC BY 4.0: Rutas de Caminos de Santiago 2020-2026, FEAACS (derived work)",
        description="The stages of the Camino Francés (layer camino_frances of IGN's Camino de Santiago WMS, read as "
        "GeoJSON): each stage's line, start and end, length in km and its FEAACS page. The 33 main stages, from the "
        "start in France to Santiago, are kept; variants and the Aragonese branch are left out. Lines are generalised "
        "by the service to about 100 m; the km are the federation's.",
        used_for=["Game: the Camino de Santiago stage by stage"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        with open(self.raw_dir / FILE, encoding="utf-8") as f:
            features = json.load(f)["features"]
        stages = main_stages(features)
        retrieved = read_manifest(self.id)[FILE]["retrieved"][:10]
        y, m, d = (int(x) for x in retrieved.split("-"))
        return {"vintage": f"Rutas de Caminos de Santiago 2020-2026 (FEAACS), IGN WMS, retrieved {d} {MONTHS[m - 1]} {y}",
                "retrieved": retrieved, "_files": [FILE], "stages": stages}

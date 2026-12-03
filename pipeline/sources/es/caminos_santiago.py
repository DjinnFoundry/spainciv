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
an end at exactly one hyphen outside parentheses. Each stage is oriented by chaining (33a comes reversed), the first one by its end nearer the second. Two names are
corrected (NAMES): the layer ends stage 17 at «El Burgo Ranero» and starts stage 18 at «El Burgo Raneros», and writes the
French town without its hyphens.

A stage's km are the ones on its FEAACS page (`url_info`, CC BY 4.0, «Etapa ES01c-33a.- De … a … ( 30,230 Km. )»), the
page the game's «Ficha» links to; the layer's `longitud_etapa` differs from it by up to a few hundred metres and is kept
only for the checks (a page more than PAGE_KM_TOLERANCE away stops the processing: the wrong page, or a page that changed).

One more quirk, handled by rule and not by stage id: 33a's line (read on 2026-12-03) runs from Santiago to Pedrouzo and
then back over itself for about 9.5 km. A stage whose ends are both too far from the previous stage's end, but which
passes through it and then retraces its own way (every point of the shorter side within RETRACE_KM of the other side's
segments), is cut there and keeps the longer side (`untangled`), and is flagged `retraced`. Its page gives 30.23 km, the
layer 30.28: both fit the doubled line (28.9 km at this resolution), not the walk (19.4 km). For such a stage the km come
from the federation's town tables, which give each town's «Kms. a Santiago»: the stage's start is the last town of the
previous stage's page (Pedrouzo, 20.19 km from Santiago), its end the last town of its own page (Santiago, 0). The
page's figure is kept as `listed_km` and the line's as `line_km`, for the stage's fold (E405).

Each stage also keeps its page's town table as `towns`, [name, km to Santiago, km to the next town] per row, for the
Camino tab's August walk (pipeline/build/spain_peregrino.py, F213); camino.json does not carry it.
"""

from __future__ import annotations

import html
import json
import math
import re

from ...core.fetch import download_many, read_manifest
from ...core.geo import geojson_lines, haversine_km
from ...core.source import Source, SourceInfo

URL = ("https://www.ign.es/wms-inspire/camino-santiago?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=camino_frances"
       "&STYLES=&CRS=CRS:84&BBOX=-9,42,0,43.5&WIDTH=8192&HEIGHT=1365&FORMAT=application/json;type=geojson")
FILE = "camino_frances.geojson"
ROUTE = "ES01"
ROADS = ("ES01a", "ES01c")  # Navarra, then the rest of the Camino Francés
STAGES = 33
# The CNIG's attribution formula for a derived work (Tipo 3), word for word: the sources list, the tab and the card (E408).
ATTRIBUTION = "Obra derivada de Rutas de Caminos de Santiago 2020-2026 CC-BY 4.0 FEAACS"
MAX_GAP_KM = 0.5  # one stage's start may lie this far from the previous stage's end
KM_TOLERANCE = 0.01
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")  # the vintage is written in English, as the other sources' (texts_es.vintage translates it)
RETRACE_KM = 0.2  # a point this near the rest of the line is on the same way
PAGES = "etapas"  # the stages' FEAACS pages, data/raw/caminos_santiago/etapas/<id>.html
PAGE_KM_TOLERANCE = 0.5  # a page's km may differ this much from the layer's longitud_etapa
# The layer's names, corrected where they disagree with each other or with the official name (E405): 18a starts where
# 17a ends, in El Burgo Ranero (INE municipality 24024); the French commune is Saint-Jean-Pied-de-Port (INSEE 64485).
NAMES = {"El Burgo Raneros": "El Burgo Ranero", "Saint Jean Pied de Port": "Saint-Jean-Pied-de-Port"}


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
    start, end = name[:cuts[0]].strip(), name[cuts[0] + 1:].strip()
    return NAMES.get(start, start), NAMES.get(end, end)


def _number(text: str) -> float:
    """«30,230» or «1.234,5» (the FEAACS's Spanish decimals) → float."""
    return float(text.replace(".", "").replace(",", "."))


HEADING = re.compile(r"Etapa\s+(ES\d\d[a-z])-(\d\d[a-z])\.-[^<]*?\(\s*([\d.,]+)\s*Km\.\s*\)", re.I)
# A town row: «[ km to the next town ] Name [ km to Santiago ]» (the leading figure is the walk to the next row, or for
# a page's last row to the next page's first; F213).
TOWN = re.compile(r"<h6>\s*\[\s*([\d.,]+)\s*\]\s*<a[^>]*>([^<]+)</a>\s*\[\s*([\d.,]+)\s+Kms\. a Santiago\s*\]", re.I)


def parse_page(text: str, stage_id: str) -> dict:
    """A stage's FEAACS page → {km (its heading's), towns: [(name, km to Santiago, km to the next town)…] in order}.
    Fails when the page is another stage's, or has no heading or no town table."""
    head = HEADING.search(text)
    if not head:
        raise RuntimeError(f"{stage_id}: no stage heading on its FEAACS page")
    if head[1] + head[2] != stage_id:
        raise RuntimeError(f"{stage_id}: its FEAACS page is stage {head[1]}{head[2]}")
    towns = [(html.unescape(m[2]).strip(), _number(m[3]), _number(m[1])) for m in TOWN.finditer(text)]
    if not towns:
        raise RuntimeError(f"{stage_id}: no town table on its FEAACS page")
    return {"km": _number(head[3]), "towns": towns}


def with_page_km(stages: list[dict], pages: list[dict]) -> list[dict]:
    """The stages with their pages' km (module docstring): the heading's, or for a `retraced` stage the difference of
    «Kms. a Santiago» between the previous page's last town and its own page's last town (its `listed_km` the
    heading's)."""
    out = []
    for k, (s, page) in enumerate(zip(stages, pages, strict=True)):
        if abs(page["km"] - s["km"]) > PAGE_KM_TOLERANCE:
            raise RuntimeError(f"{s['id']}: its page gives {page['km']} km, the layer {s['km']}")
        s = {**s, "km": page["km"]}
        if s["retraced"]:
            if not k:
                raise RuntimeError(f"{s['id']}: a retraced first stage has no previous page to start from")
            s["listed_km"] = page["km"]
            s["km"] = round(pages[k - 1]["towns"][-1][1] - page["towns"][-1][1], 2)
            s["line_km"] = round(sum(haversine_km(a, b) for a, b in zip(s["line"], s["line"][1:])), 1)
        out.append(s)
    return out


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


def main_features(features: list[dict]) -> list[dict]:
    """The layer's features of the Camino Francés's main stages, in order (unchecked)."""
    picked = [f for f in features
              if f["properties"].get("id_agrupa") == ROUTE and f["properties"].get("id_camino") in ROADS
              and str(f["properties"].get("id_etapa", "")).endswith("a")]
    return sorted(picked, key=lambda f: (f["properties"]["id_camino"], f["properties"]["id_etapa"]))


def main_stages(features: list[dict], stages: int = STAGES) -> list[dict]:
    """The Camino Francés's main stages in order, oriented and checked (module docstring): [{id, from, to, km (the
    layer's), url, retraced, line: [(lon, lat)…]}]."""
    picked = main_features(features)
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
    for k, f in enumerate(picked):
        p = f["properties"]
        line, retraced = _joined(f["geometry"]), False
        if k == 0 and len(picked) > 1:  # the first stage ends at the end nearer to either end of the second
            second = _joined(picked[1]["geometry"])
            near = lambda pt: min(haversine_km(pt, second[0]), haversine_km(pt, second[-1]))
            if near(line[0]) < near(line[-1]):
                line = line[::-1]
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
    return out


class CaminosSantiago(Source):
    info = SourceInfo(
        id="caminos_santiago",
        title="Camino de Santiago: the Camino Francés stage by stage",
        publisher="FEAACS, served by IGN (Camino de Santiago WMS)",
        homepage="https://centrodedescargas.cnig.es/CentroDescargas/camino-santiago",
        license=ATTRIBUTION,
        description="The stages of the Camino Francés (layer camino_frances of IGN's Camino de Santiago WMS, read as "
        "GeoJSON): each stage's line, start and end, length in km and its FEAACS page. The 33 main stages, from the "
        "start in France to Santiago, are kept; variants and the Aragonese branch are left out. Lines are generalised "
        "by the service to about 100 m. Each stage's km are those of its FEAACS page (also read), or, where the layer's "
        "line runs back over itself, the difference of the pages' «Kms. a Santiago».",
        used_for=["Game: the Camino de Santiago stage by stage"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)
        pages = [(f["properties"]["url_info"], self.page(f["properties"]["id_camino"] + f["properties"]["id_etapa"]))
                 for f in main_features(self.features())]
        download_many(self.id, pages, force=force, delay=0.5)

    @staticmethod
    def page(stage_id: str) -> str:
        return f"{PAGES}/{stage_id}.html"

    def features(self) -> list[dict]:
        with open(self.raw_dir / FILE, encoding="utf-8") as f:
            return json.load(f)["features"]

    def process(self):
        stages = main_stages(self.features())
        pages = [parse_page((self.raw_dir / self.page(s["id"])).read_text(encoding="utf-8"), s["id"]) for s in stages]
        stages = [{**s, "towns": [list(x) for x in page["towns"]]} for s, page in zip(with_page_km(stages, pages), pages)]
        retrieved = read_manifest(self.id)[FILE]["retrieved"][:10]
        y, m, d = (int(x) for x in retrieved.split("-"))
        return {"vintage": f"Rutas de Caminos de Santiago 2020-2026 (FEAACS), IGN WMS, retrieved {d} {MONTHS[m - 1]} {y}",
                "retrieved": retrieved, "_files": [FILE, *(self.page(s["id"]) for s in stages)], "stages": stages}

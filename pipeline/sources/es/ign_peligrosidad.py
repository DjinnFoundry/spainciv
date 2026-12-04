"""Seismic hazard of Spain (IGN, 2016 map for the Spanish National Annex to UNE-EN 1998, Eurocode 8): the peak ground
acceleration (PGA, in g) for a return period of 475 years on a 0.1° grid, for the lens «Aceleración sísmica»
(pipeline/build/spain_sismo.py; DECISIONS F236, E572).

The IGN publishes the map as a calculator by point (HOMEPAGE). The calculator reads one text file, GRID_URL, with a
line `lon;lat;PGA;K` per node (7047 nodes, 0.1° apart, the peninsula, the Balearics, the Canaries, Ceuta and Melilla;
mixed decimals), and interpolates in the page's script and in its main.js (FORMULA_URL). pga_at() repeats that:

* the four nodes around the point, from floor and ceil of 10·lat and 10·lon; if one is missing there is no value (the
  calculator says «fuera de la zona de cálculo»);
* the great-circle distance to each, acos(sin·sin + cos·cos·cos(Δlon))·6371 km with π written 3.141592, rounded to 3
  decimals (main.js `distancia`, which returns toFixed(3));
* a distance of 0 takes the south-west node's PGA; otherwise the PGA weighted by the inverse distances.

The calculator prints 2 decimals; pga_at() returns the full figure. K (the contribution coefficient) is not used.
"""

from __future__ import annotations

import math

from ...core.source import Source, SourceInfo
from .tls import HARICA_ROOT

HOMEPAGE = "https://www.ign.es/web/ign/portal/sis-peligrosidad-sismica"
GRID_URL = "https://www.ign.es/IGN-SIS-Peligrosidad-portlet/js/files/rejillatotal.txt"
FORMULA_URL = "https://www.ign.es/IGN-SIS-Peligrosidad-portlet/js/main.js"
BOOK_URL = "https://www.ign.es/resources/acercaDe/libDigPub/ActualizacionMapasPeligrosidadSismica2012.pdf"
BOOK_DOI = "https://doi.org/10.7419/162.05.2017"
LEGAL_URL = "https://www.ign.es/web/ign/portal/info-aviso-legal"
LICENSE = ("IGN licence of use under Orden FOM/2807/2015, compatible with CC BY 4.0 (IGN legal notice): reuse citing "
           "«© Instituto Geográfico Nacional»")
FILE = "rejillatotal.txt"
PI = 3.141592  # as main.js writes it
EARTH_KM = 6371
FLOOR = 40  # thousandths of g: the value of a node block in the Balearics and on the Canaries' edges (check NOTE)


def km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """main.js `distancia`: the great-circle distance in km, rounded to 3 decimals. The cosine is clamped to 1 (two
    equal points can round past it, where JavaScript's acos gives NaN)."""
    r = 2 * PI / 360
    c = math.sin(lat1 * r) * math.sin(lat2 * r) + math.cos(lat1 * r) * math.cos(lat2 * r) * math.cos((lon2 - lon1) * r)
    return round(math.acos(min(1.0, c)) * EARTH_KM, 3)


def parse(text: str) -> list[tuple[int, int, float]]:
    """The grid's lines as (lon10, lat10, pga): the coordinates as whole tenths of a degree."""
    nodes = []
    for line in text.splitlines():
        parts = line.strip().split(";")
        if len(parts) < 3 or not parts[0].strip():
            continue
        nodes.append((round(float(parts[0]) * 10), round(float(parts[1]) * 10), float(parts[2])))
    return nodes


def pga_at(nodes: dict[tuple[int, int], float], lon: float, lat: float) -> float | None:
    """The calculator's PGA at a point, from {(lon10, lat10): pga}; None when one of the four nodes around it is
    missing."""
    a, d = 10 * lat, 10 * lon
    la0, la1, lo0, lo1 = math.floor(a), math.ceil(a), math.floor(d), math.ceil(d)
    corners = [(lo0, la0), (lo0, la1), (lo1, la1), (lo1, la0)]  # SW, NW, NE, SE as main.js lists them
    if any(c not in nodes for c in corners):
        return None
    dist = [km(lon, lat, x / 10, y / 10) for x, y in corners]
    if any(v == 0 for v in dist):
        return nodes[corners[0]]
    return sum(nodes[c] / v for c, v in zip(corners, dist)) / sum(1 / v for v in dist)


class IgnPeligrosidad(Source):
    info = SourceInfo(
        id="ign_peligrosidad",
        title="Seismic hazard of Spain: peak ground acceleration for a 475-year return period (2016 map, National "
        "Annex to UNE-EN 1998)",
        publisher="Instituto Geográfico Nacional (IGN)",
        homepage=HOMEPAGE,
        license=LICENSE,
        description="The peak ground acceleration (PGA, in g) the IGN computes for a return period of 475 years, on "
        "the 0.1° grid its online calculator reads (rejillatotal.txt). Each land hex takes the calculator's value at "
        "its centre, with the calculator's own formula: the four grid nodes around the point weighted by the inverse "
        "of their distance. It says how hard the ground can shake, not how buildings respond.",
        used_for=["«Aceleración sísmica» lens", "«¿Aguanta tu casa?» panel"],
    )

    def fetch(self, force=False):
        self.download(GRID_URL, FILE, force=force, cafile=HARICA_ROOT)  # GEANT TLS RSA 1, under HARICA's root

    def process(self):
        nodes = parse((self.raw_dir / FILE).read_text(encoding="utf-8"))
        keys = [(x, y) for x, y, _ in nodes]
        if len(set(keys)) != len(keys):
            raise RuntimeError(f"{self.id}: repeated nodes in {FILE}")
        return {
            "vintage": "IGN, Peligrosidad sísmica de España (2016)",
            "_files": [FILE],
            "rule": "PGA (g) for a return period of 475 years; inverse-distance interpolation of the four nodes around "
                    "a point, as the IGN calculator does",
            "nodes": [[x, y, p] for x, y, p in nodes],
            "floor_nodes": sum(round(p * 1000, 6) == FLOOR for _, _, p in nodes),
        }

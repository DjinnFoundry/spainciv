"""Drinking-water points along the Camino Francés from OpenStreetMap (ODbL), in one cached Overpass query, for the
Camino tab's «Andar en agosto» (pipeline/build/spain_peregrino.py; DECISIONS F212, E527).

The query is pinned: every node, way or relation tagged amenity=drinking_water or drinking_water=yes in the box lat
42.2..43.2, lon -8.6..-1.2, which holds the whole Camino Francés, its first stage's French km included. Overpass answers
406 to a request without a User-Agent; core.fetch sends the repo's, and retries a 429 or a 5xx ("server at capacity")
with backoff.

What is kept (`keep`): water infrastructure only. amenity=drinking_water unless drinking_water is no, untreated or
conditional; a fountain or water point (amenity), a tap or well (man_made) or a spring (natural) tagged
drinking_water=yes. Everything else with drinking_water=yes is a place that has water, not a water point (a camp site, a
motorhome area, a rest area, toilets, a shelter, a trough), and goes; so does any feature with a tourism, leisure or
highway tag, and one with access private, customers, permit or no, or a disused:amenity tag. Mappers are volunteers:
towns and the Camino's busy stretches are better mapped than the countryside, so a stretch without a mapped fountain may
well have one nobody has tagged.
"""

from __future__ import annotations

import csv
import io
import urllib.parse

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .caminos_santiago import MONTHS
from .osm_bares import OVERPASS

BOX = (42.2, -8.6, 43.2, -1.2)  # south, west, north, east
_BOX = ",".join(str(x) for x in BOX)
QUERY = ('[out:csv(::type,::id,::lat,::lon,amenity,man_made,natural,drinking_water,access,"disused:amenity",tourism,'
         'leisure,highway;true;"\\t")]'
         f'[timeout:180];(nwr["amenity"="drinking_water"]({_BOX});nwr["drinking_water"="yes"]({_BOX}););out center;')
URL = OVERPASS + urllib.parse.quote(QUERY)
FILE = "drinking_water.tsv"
NOT_DRINKABLE = ("no", "untreated", "conditional")  # drinking_water values that drop an amenity=drinking_water
WATER_AMENITY = ("fountain", "water_point")  # with drinking_water=yes, a water point
WATER_MAN_MADE = ("water_tap", "water_well")  # with drinking_water=yes, a water point
PLACE_TAGS = ("tourism", "leisure", "highway")  # a feature with one of these is a place that has water (a camp site)
CLOSED = ("private", "customers", "permit", "no")  # access values that close a point to a walker


def keep(row: dict) -> bool:
    """Whether a row of the query's TSV is a drinking-water point open to a walker (module docstring)."""
    if row.get("disused:amenity") or row.get("access") in CLOSED or not row.get("@lat"):
        return False
    if any(row.get(tag) for tag in PLACE_TAGS):
        return False
    amenity, water = row.get("amenity", ""), row.get("drinking_water", "")
    if amenity == "drinking_water":
        return water not in NOT_DRINKABLE
    infrastructure = amenity in WATER_AMENITY or row.get("man_made") in WATER_MAN_MADE or row.get("natural") == "spring"
    return water == "yes" and infrastructure


def points(text: str) -> list[list]:
    """The kept rows as [lon, lat, osm type, osm id], sorted by type and id."""
    rows = csv.DictReader(io.StringIO(text), delimiter="\t")
    out = [[round(float(r["@lon"]), 6), round(float(r["@lat"]), 6), r["@type"], int(r["@id"])] for r in rows if keep(r)]
    return sorted(out, key=lambda p: (p[2], p[3]))


class OsmFuentes(Source):
    info = SourceInfo(
        id="osm_fuentes",
        title="Drinking water along the Camino Francés (OpenStreetMap, amenity=drinking_water and drinking_water=yes)",
        publisher="OpenStreetMap contributors, via the Overpass API",
        homepage="https://wiki.openstreetmap.org/wiki/Tag:amenity%3Ddrinking_water",
        license="ODbL 1.0 (© OpenStreetMap contributors)",
        description="Every OpenStreetMap node, way or relation tagged amenity=drinking_water or drinking_water=yes in "
        "the box of the Camino Francés (lat 42.2 to 43.2, lon -8.6 to -1.2), at its position (the centre of a way). "
        "Only water points are kept: drinking fountains, and fountains, water points, taps, wells and springs "
        "marked drinkable; camp sites, rest areas, toilets, shelters and troughs that have water are left out, as are "
        "points marked not drinkable, private, for customers, by permit or disused. Volunteer-mapped: many village "
        "fountains are missing.",
        used_for=["Game: the Camino tab's August walk (fountains within 250 m of each stage)"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        retrieved = read_manifest(self.id)[FILE]["retrieved"][:10]
        y, m, d = (int(x) for x in retrieved.split("-"))
        return {"vintage": f"OpenStreetMap, retrieved {d} {MONTHS[m - 1]} {y}", "retrieved": retrieved, "_files": [FILE],
                "points": points((self.raw_dir / FILE).read_text(encoding="utf-8"))}

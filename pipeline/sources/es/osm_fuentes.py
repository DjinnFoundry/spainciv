"""Drinking-water points along the Camino Francés from OpenStreetMap (ODbL), in one cached Overpass query, for the
Camino tab's «Andar en agosto» (pipeline/build/spain_peregrino.py; DECISIONS F212, E527).

The query is pinned: every node, way or relation tagged amenity=drinking_water or drinking_water=yes in the box lat
42.2..43.2, lon -8.6..-1.2, which holds the whole Camino Francés, its first stage's French km included. Overpass answers
406 to a request without a User-Agent; core.fetch sends the repo's, and retries a 429 or a 5xx ("server at capacity")
with backoff.

What is kept (KEEP): amenity=drinking_water unless drinking_water is no, untreated or conditional; any other feature
with drinking_water=yes (a spring, a fountain, a water point, a tap) except toilets, shelters and watering places (for
animals); never one with access private, customers or no, or a disused:amenity tag. Mappers are volunteers: towns and
the Camino's busy stretches are better mapped than the countryside, so a stretch without a mapped fountain may well have
one nobody has tagged.
"""

from __future__ import annotations

import csv
import io
import urllib.parse

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .osm_bares import OVERPASS

BOX = (42.2, -8.6, 43.2, -1.2)  # south, west, north, east
_BOX = ",".join(str(x) for x in BOX)
QUERY = ('[out:csv(::type,::id,::lat,::lon,amenity,man_made,natural,drinking_water,access,"disused:amenity";true;"\\t")]'
         f'[timeout:180];(nwr["amenity"="drinking_water"]({_BOX});nwr["drinking_water"="yes"]({_BOX}););out center;')
URL = OVERPASS + urllib.parse.quote(QUERY)
FILE = "drinking_water.tsv"
NOT_DRINKABLE = ("no", "untreated", "conditional")  # drinking_water values that drop an amenity=drinking_water
NOT_FOR_PEOPLE = ("toilets", "shelter", "watering_place")  # amenities whose drinking_water=yes is not a fountain
CLOSED = ("private", "customers", "no")  # access values that close a point to a walker


def keep(row: dict) -> bool:
    """Whether a row of the query's TSV is a drinking-water point open to a walker (module docstring)."""
    if row.get("disused:amenity") or row.get("access") in CLOSED or not row.get("@lat"):
        return False
    amenity, water = row.get("amenity", ""), row.get("drinking_water", "")
    if amenity == "drinking_water":
        return water not in NOT_DRINKABLE
    return water == "yes" and amenity not in NOT_FOR_PEOPLE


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
        "Points marked not drinkable, private, for customers or disused are left out, as are toilets, shelters and "
        "animal troughs. Volunteer-mapped: many village fountains are missing.",
        used_for=["Game: the Camino tab's August walk (fountains within 250 m of each stage)"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        retrieved = read_manifest(self.id)[FILE]["retrieved"][:10]
        return {"vintage": f"OpenStreetMap, {retrieved}", "retrieved": retrieved, "_files": [FILE],
                "points": points((self.raw_dir / FILE).read_text(encoding="utf-8"))}

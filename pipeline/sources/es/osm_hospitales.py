"""Hospitals in OpenStreetMap (amenity=hospital), by name and position, one cached Overpass query (DECISIONS F68).

The CNH lists hospitals by address only. A hospital mapped in OSM with a name that matches the CNH's, inside the same
municipality, is placed there (sources/es/health_places.py); the others go to the geocoder. OSM has no CNH code tag.
"""

from __future__ import annotations

import csv
import io
import urllib.parse

from ...core.source import Source, SourceInfo
from .playas import OSM_COLUMNS, OVERPASS, names_of, provenance

QUERY = (f'[out:csv(::type,::id,::lat,::lon,{OSM_COLUMNS};false;"\\t")]'
         '[timeout:180];area["ISO3166-1"="ES"][admin_level=2]->.es;nwr["amenity"="hospital"](area.es);out center;')
FILE = "hospitals.tsv"


class OsmHospitales(Source):
    info = SourceInfo(
        id="osm_hospitales",
        title="Hospitals in Spain (OpenStreetMap, amenity=hospital)",
        publisher="OpenStreetMap contributors, via the Overpass API",
        homepage="https://www.openstreetmap.org/",
        license="ODbL 1.0 (© OpenStreetMap contributors)",
        description="Every OpenStreetMap node, way or relation in Spain tagged amenity=hospital, at its position (the "
        "centre of a way), with its names (name, name:es, name:ca, name:gl, name:eu, name:ast, alt_name, "
        "official_name, loc_name, old_name). Volunteer-mapped; no link to the national catalogue.",
        used_for=["Hospital lens: where a catalogue hospital is, when its name matches"],
    )

    def fetch(self, force=False):
        self.download(OVERPASS + urllib.parse.quote(QUERY), FILE, force=force)

    def process(self):
        text = (self.raw_dir / FILE).read_text(encoding="utf-8")
        rows = csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE)
        found = [{"id": f"{kind}/{osm_id}", "names": names_of(*names), "lonlat": [round(float(lon), 5), round(float(lat), 5)]}
                 for kind, osm_id, lat, lon, *names in rows if lat]
        return {**provenance(self.id, "OpenStreetMap", FILE), "hospitals": [h for h in found if h["names"]]}

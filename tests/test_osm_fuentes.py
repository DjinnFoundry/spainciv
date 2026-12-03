"""Drinking water along the Camino Francés from OpenStreetMap (pipeline/sources/es/osm_fuentes.py; DECISIONS F212,
E527): the pinned query, what is kept and dropped, and the vintage from the manifest."""

import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from pipeline.core import fetch
from pipeline.sources.es import osm_fuentes as O

HEADER = ("@type\t@id\t@lat\t@lon\tamenity\tman_made\tnatural\tdrinking_water\taccess\tdisused:amenity\ttourism\tleisure"
          "\thighway")
# (id, amenity, man_made, natural, drinking_water, access, disused:amenity, tourism, leisure, highway, kept)
ROWS = [
    (1, "drinking_water", "", "", "", "", "", "", "", "", True),
    (2, "drinking_water", "", "", "yes", "yes", "", "", "", "", True),
    (3, "drinking_water", "", "", "no", "", "", "", "", "", False),
    (4, "drinking_water", "", "", "untreated", "", "", "", "", "", False),
    (5, "drinking_water", "", "", "conditional", "", "", "", "", "", False),
    (6, "fountain", "", "", "yes", "", "", "", "", "", True),
    (7, "", "", "spring", "yes", "", "", "", "", "", True),
    (8, "", "water_tap", "", "yes", "permissive", "", "", "", "", True),
    (9, "water_point", "", "", "yes", "", "", "", "", "", True),
    (10, "toilets", "", "", "yes", "", "", "", "", "", False),
    (11, "shelter", "", "", "yes", "", "", "", "", "", False),
    (12, "watering_place", "", "", "yes", "", "", "", "", "", False),
    (13, "drinking_water", "", "", "", "private", "", "", "", "", False),
    (14, "drinking_water", "", "", "", "customers", "", "", "", "", False),
    (15, "drinking_water", "", "", "", "no", "", "", "", "", False),
    (16, "", "", "", "", "", "drinking_water", "", "", "", False),
    (17, "fountain", "", "", "", "", "", "", "", "", False),  # a fountain not tagged drinkable
    (18, "", "", "", "yes", "", "", "camp_site", "", "", False),  # a camp site with drinking water
    (19, "", "", "", "yes", "", "", "caravan_site", "", "", False),  # a motorhome area
    (20, "", "", "", "yes", "", "", "", "", "rest_area", False),  # a rest area
    (21, "drinking_water", "", "", "", "", "", "camp_site", "", "", False),  # a camp site mapped as a fountain
    (22, "drinking_water", "", "", "", "permit", "", "", "", "", False),
    (23, "", "water_well", "", "yes", "", "", "", "", "", True),
    (24, "", "", "", "yes", "", "", "", "", "", False),  # drinking water on nothing that says what it is
    (25, "", "", "", "yes", "", "", "", "park", "", False),
]


def tsv() -> str:
    lines = [HEADER]
    for k, *tags, _ in ROWS:
        lines.append("\t".join(["node", str(k), f"42.{k:02d}", f"-3.{k:02d}", *tags]))
    lines.append("way\t99\t42.5\t-3.5\tdrinking_water" + "\t" * 8)  # a way, at its centre
    return "\n".join(lines) + "\n"


class FilterTest(unittest.TestCase):
    def test_keeps_drinking_water_open_to_a_walker(self):
        got = O.points(tsv())
        kept = [k for k, *_, keep in ROWS if keep]
        self.assertEqual([p[3] for p in got if p[2] == "node"], kept)
        self.assertEqual(got[-1], [-3.5, 42.5, "way", 99])
        self.assertEqual(got[0], [-3.01, 42.01, "node", 1])

    def test_each_dropped_combination(self):
        rows = {k: dict(zip(HEADER.split("\t")[4:], r)) for k, *r, _ in ROWS}
        for k, *_, keep in ROWS:
            self.assertEqual(O.keep({"@lat": "42", **rows[k]}), keep, k)


class QueryTest(unittest.TestCase):
    def test_the_url_is_the_pinned_query(self):
        query = urllib.parse.unquote(O.URL.removeprefix(O.OVERPASS))
        self.assertEqual(query, '[out:csv(::type,::id,::lat,::lon,amenity,man_made,natural,drinking_water,access,'
                                '"disused:amenity",tourism,leisure,highway;true;"\\t")][timeout:180];(nwr["amenity"="drinking_water"]'
                                '(42.2,-8.6,43.2,-1.2);nwr["drinking_water"="yes"](42.2,-8.6,43.2,-1.2););out center;')
        self.assertTrue(O.URL.startswith("https://overpass-api.de/api/interpreter?data="))


class ProcessTest(unittest.TestCase):
    def test_vintage_from_the_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            folder = raw / "osm_fuentes"
            folder.mkdir()
            (folder / O.FILE).write_text(tsv(), encoding="utf-8")
            (folder / "manifest.json").write_text(json.dumps({O.FILE: {"retrieved": "2026-12-03T21:58:00+00:00"}}))
            with mock.patch.object(fetch, "RAW", raw), mock.patch("pipeline.core.source.RAW", raw):
                got = O.OsmFuentes().process()
        self.assertEqual(got["vintage"], "OpenStreetMap, retrieved 3 December 2026")
        self.assertEqual(got["_files"], [O.FILE])
        self.assertEqual(len(got["points"]), sum(r[-1] for r in ROWS) + 1)


if __name__ == "__main__":
    unittest.main()

"""The OpenStreetMap road graph (pipeline/sources/es/osm_carreteras.py) on tiny synthetic shapefiles: junctions by
shared coordinates, degree-2 contraction that keeps the sums, the class filter, maxspeed × 0.8, restricted ids
dropped, ways repeated across overlapping regions, and fetch (roads layer kept, md5 checked, Overpass retried)."""

import hashlib
import io
import json
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.core import fetch
from pipeline.core.geo import flat_km
from pipeline.sources.es import osm_carreteras as O
from test_dbf import make_dbf
from test_shp import record, shapefile

FIELDS = [("osm_id", "C", 12, 0), ("fclass", "C", 28, 0), ("maxspeed", "N", 3, 0), ("ref", "C", 20, 0)]

# A (0, 40) ─ B ─ C ─ D: one motorway in two ways (A-1) that meet at C; a primary road with a limit of 100 from B to E;
# a tertiary road from D to F; a residential street and a restricted secondary road that must not count.
A, B, C, D, E, F = (0.0, 40.0), (0.01, 40.0), (0.02, 40.0), (0.03, 40.0), (0.01, 40.01), (0.05, 40.0)
WAYS = [
    ("1", "motorway", 0, "A-1", [A, B, C]),
    ("2", "motorway", 0, "A-1", [C, D]),
    ("3", "primary", 100, "N-3", [B, E]),
    ("4", "residential", 0, "", [E, F]),
    ("5", "secondary", 0, "", [A, E]),
    ("6", "tertiary", 0, "", [D, F]),
]


def layer(ways) -> tuple[bytes, bytes]:
    shp = shapefile(3, [record(k + 1, 3, [pts]) for k, (*_, pts) in enumerate(ways)])
    dbf = make_dbf(FIELDS, [[i, cls, ms, ref] for i, cls, ms, ref, _ in ways])
    return shp, dbf


def opener(shp: bytes, dbf: bytes):
    return lambda ext: io.BytesIO(shp if ext == "shp" else dbf)


def graph(*regions, restricted=frozenset({5})):
    ways, stats = O.read_ways([(f"r{k}", opener(*layer(w))) for k, w in enumerate(regions)], set(restricted))
    return O.build_graph(ways), stats


def edges(g) -> dict:
    """{(from node, to node) as lon/lat pairs sorted: (seconds, metres, class, ref)}."""
    out = {}
    for a, b, s, m, c, r in zip(g["a"], g["b"], g["s"], g["m"], g["cls"], g["ref"]):
        key = tuple(sorted((tuple(g["nodes"][a]), tuple(g["nodes"][b]))))
        out[key] = (s, m, O.CLASSES[c], g["refs"][r])
    return out


def km(*pts) -> float:
    return sum(flat_km(p, q) for p, q in zip(pts, pts[1:]))


class GraphTest(unittest.TestCase):
    def test_junctions_contraction_classes_speeds_and_restricted_ways(self):
        g, stats = graph(WAYS)
        self.assertEqual(stats["restricted"], 1)
        self.assertEqual(sorted(map(tuple, g["nodes"])), sorted([A, B, D, E, F]))  # C is contracted
        got = edges(g)
        self.assertEqual(set(got), {(A, B), (B, D), (B, E), (D, F)})
        s, m, cls, ref = got[(B, D)]  # through C: the two ways' stretches summed
        self.assertEqual((cls, ref), ("motorway", "A-1"))
        self.assertAlmostEqual(m, km(B, C, D) * 1000, delta=1)
        self.assertAlmostEqual(s, km(B, C, D) / 90 * 3600, delta=0.2)
        s, m, cls, _ = got[(B, E)]  # maxspeed 100 × 0.8
        self.assertAlmostEqual(s, km(B, E) / 80 * 3600, delta=0.2)
        s, m, cls, ref = got[(D, F)]  # D is a node: the class and ref change there
        self.assertEqual((cls, ref), ("tertiary", ""))
        self.assertAlmostEqual(s, km(D, F) / 40 * 3600, delta=0.2)
        self.assertGreater(g["km"]["motorway"], 0)
        self.assertNotIn("residential", g["km"])
        self.assertAlmostEqual(g["km_maxspeed"], km(B, E) / (km(A, B, C, D) + km(B, E) + km(D, F)), places=3)

    def test_inner_points_are_thinned_and_ordered(self):
        pts = [(0.0, 40.0)] + [(0.0005 * k, 40.0) for k in range(1, 41)]  # 40 stretches of about 43 m
        g, _ = graph([("1", "unclassified", 0, "", pts)])
        line = g["line"][0]
        self.assertEqual(len(g["a"]), 1)
        inner = list(zip(line[0::2], line[1::2]))
        self.assertTrue(3 <= len(inner) <= 8, inner)  # one every LINE_STEP_M or so, ends left out
        start = g["nodes"][g["a"][0]]
        self.assertEqual(inner, sorted(inner, reverse=start[0] > inner[0][0]))

    def test_a_way_in_two_regions_counts_once(self):
        alone, _ = graph(WAYS)
        clipped = [("1", "motorway", 0, "A-1", [B, C])]  # the same way, cut at the region's border
        twice, stats = graph(WAYS, WAYS[:2] + clipped)
        self.assertEqual(edges(twice), edges(alone))
        self.assertEqual(stats["repeated_segments"], 4)  # A-B, B-C, C-D, and B-C once more in the clipped copy
        more = [("1", "motorway", 0, "A-1", [A, B, C, (0.02, 40.02)])]  # the other region holds a longer piece
        g, _ = graph(WAYS, more)
        self.assertIn(((0.02, 40.0), (0.02, 40.02)), edges(g))

    def test_a_closed_loop_without_other_roads_is_left_out(self):
        loop = [("9", "tertiary", 0, "", [(1.0, 40.0), (1.01, 40.0), (1.01, 40.01), (1.0, 40.0)])]
        g, _ = graph(loop)
        self.assertEqual(g["a"], [])

    def test_restricted_ids_follow_the_access_hierarchy(self):
        text = ("@id\tmotorcar\tmotor_vehicle\tvehicle\taccess\n"
                "1\t\t\t\tprivate\n2\t\tyes\t\tprivate\n3\tno\t\t\t\n4\t\t\t\tdestination\n5\t\t\t\tagricultural;no\n"
                "6\t\t\t\tyes\n")
        self.assertEqual(O.restricted_ids(text), {1, 3, 5})
        with self.assertRaises(ValueError):
            O.restricted_ids("<html>runtime error</html>")
        with self.assertRaises(ValueError):
            O.restricted_ids("@id\tmotorcar\nremark: timed out\n")

    def test_small_helpers(self):
        self.assertEqual(O.extract_date("https://x/europe/spain/aragon/aragon-261130-free.shp.zip"), "2026-11-30")
        self.assertIsNone(O.extract_date("https://x/aragon-latest-free.shp.zip"))
        self.assertEqual(O.speed_of("primary", 0), 65)
        self.assertEqual(O.speed_of("primary", 120), 96)
        self.assertEqual(O.lonlat(O.point_key(-3.7038, 40.4168)), (-3.7038, 40.4168))
        self.assertEqual(O.region_url("africa", "canary-islands"),
                         "https://download.geofabrik.de/africa/canary-islands/canary-islands-latest-free.shp.zip")
        self.assertIn('way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified)(_link)?$"]["access"]',
                      O.RESTRICTED_QUERY)


class Response(io.BytesIO):
    def __init__(self, body: bytes, url: str):
        super().__init__(body)
        self.status, self.url = 200, url
        self.headers = {"Content-Type": "application/zip", "Content-Length": str(len(body))}

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def full_zip(ways) -> bytes:
    shp, dbf = layer(ways)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in O.LAYER_FILES:
            z.writestr(f, shp if f.endswith(".shp") else dbf if f.endswith(".dbf") else b"x")
        z.writestr("gis_osm_buildings_a_free_1.shp", b"not kept")
    return buf.getvalue()


class FetchTest(unittest.TestCase):
    REGIONS = [("europe/spain", "uno"), ("africa", "dos")]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)
        self.sleeps = []
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch("pipeline.core.source.RAW", self.raw),
                  mock.patch.object(fetch, "OFFLINE", False), mock.patch.object(fetch, "BACKOFF", 0.0),
                  mock.patch.object(O, "REGIONS", self.REGIONS),
                  mock.patch.object(O.time, "sleep", side_effect=self.sleeps.append),
                  mock.patch.object(fetch.time, "sleep", side_effect=self.sleeps.append),
                  mock.patch("sys.stdout", io.StringIO())):
            p.start()
            self.addCleanup(p.stop)
        self.zips = {"uno": full_zip(WAYS), "dos": full_zip(WAYS[:2])}
        self.overpass = [urllib.error.HTTPError("o", 504, "at capacity", {}, io.BytesIO())] * 3
        self.calls = []
        self.bad_md5 = False

    def urlopen(self, req, timeout=None, context=None):
        url = req.full_url
        self.calls.append(url)
        if url.startswith(O.OVERPASS):
            if self.overpass:
                raise self.overpass.pop(0)
            return Response(b"@id\tmotorcar\tmotor_vehicle\tvehicle\taccess\n5\t\t\t\tprivate\n", url)
        region = url.rsplit("/", 1)[-1].split("-")[0]
        dated = url.replace("latest", "261130")
        if url.endswith(".md5"):
            body = self.zips[region] + (b"!" if self.bad_md5 else b"")
            return Response(f"{hashlib.md5(body).hexdigest()}  {region}-261130-free.shp.zip\n".encode(), url)
        return Response(self.zips[region], dated)

    def run_fetch(self, force=False):
        with mock.patch.object(fetch.urllib.request, "urlopen", side_effect=self.urlopen):
            O.OsmCarreteras().fetch(force=force)

    def test_keeps_the_roads_layer_checks_md5_and_retries_overpass(self):
        self.run_fetch()
        self.assertEqual(len([s for s in self.sleeps if s >= O.OVERPASS_WAIT_S]), 1)  # fetch's own 3 tries, then ours
        manifest = fetch.read_manifest("osm_carreteras")
        self.assertEqual(sorted(manifest), ["restringidas.tsv", "roads/dos.zip", "roads/uno.zip"])
        entry = manifest["roads/uno.zip"]
        self.assertTrue(entry["final_url"].endswith("/europe/spain/uno/uno-261130-free.shp.zip"))
        self.assertEqual(entry["source_md5"], hashlib.md5(self.zips["uno"]).hexdigest())
        self.assertEqual(entry["source_bytes"], len(self.zips["uno"]))
        kept = self.raw / "osm_carreteras/roads/uno.zip"
        self.assertEqual(entry["sha256"], hashlib.sha256(kept.read_bytes()).hexdigest())
        with zipfile.ZipFile(kept) as z:
            self.assertEqual(sorted(z.namelist()), sorted(O.LAYER_FILES))
        self.assertFalse(any((self.raw / "osm_carreteras" / O.FULL_DIR).iterdir()))
        out = O.OsmCarreteras().process()
        self.assertEqual(out["vintage"], "OpenStreetMap (Geofabrik), 2026-11-30")
        self.assertEqual(out["restricted"], {"listed": 1, "dropped": 1})
        self.assertEqual(out["repeated"]["ways"], 2)
        self.assertEqual(len(out["a"]), 4)
        n = len(self.calls)
        self.run_fetch()  # resumable: nothing is asked again
        self.assertEqual(len(self.calls), n)

    def test_a_wrong_md5_keeps_nothing(self):
        self.overpass = []
        self.bad_md5 = True
        with self.assertRaises(RuntimeError):
            self.run_fetch()
        self.assertFalse((self.raw / "osm_carreteras/roads/uno.zip").exists())
        self.assertNotIn("full/uno-free.shp.zip", fetch.read_manifest("osm_carreteras"))

    def test_overpass_that_never_answers_fails_clearly(self):
        self.overpass = [urllib.error.HTTPError("o", 429, "busy", {}, io.BytesIO())] * 100
        with self.assertRaisesRegex(RuntimeError, "Overpass did not answer"):
            self.run_fetch()
        self.assertEqual(json.loads(json.dumps(fetch.read_manifest("osm_carreteras"))), {})


if __name__ == "__main__":
    unittest.main()

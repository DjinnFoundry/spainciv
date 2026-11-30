"""The CartoCiudad cache (pipeline/sources/es/cartociudad.py): trimmed answers, resuming from partial JSON lines and
the pairs still to route."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import fetch as core_fetch
from pipeline.core import source as core_source
from pipeline.sources.es import cartociudad as cc
from pipeline.sources.es import health_places as hp


class TrimTest(unittest.TestCase):
    def test_route_found_is_a_string_and_time_is_milliseconds(self):
        body = json.dumps({"found": "true", "distance": "43688.18", "time": "1958619", "geom": "o}lcG…",
                           "instructionsData": "{…}"})
        self.assertEqual(cc.trim_route((-2.03, 42.67), (-1.64, 42.81), body),
                         {"o": [-2.03, 42.67], "d": [-1.64, 42.81], "found": True, "m": 43688, "s": 1959})

    def test_route_not_found(self):
        rec = cc.trim_route((1.43, 38.71), (1.43, 38.91), json.dumps({"found": "false"}))
        self.assertEqual(rec, {"o": [1.43, 38.71], "d": [1.43, 38.91], "found": False})

    def test_empty_geocoder_body(self):
        self.assertIsNone(cc.trim_geocode("", "find"))
        self.assertIsNone(cc.trim_geocode("  \n", "find_id"))
        self.assertEqual(cc.trim_geocode("", "candidates"), [])

    def test_geocoder_fields_kept(self):
        body = json.dumps({"id": "a", "type": "portal", "muniCode": "31097", "lat": 42.68, "lng": -2.04, "address": "x",
                           "geom": "POINT(…)", "poblacion": "Estella"})
        self.assertEqual(cc.trim_geocode(body, "find"), {"type": "portal", "muniCode": "31097", "lat": 42.68,
                                                         "lng": -2.04, "id": "a", "poblacion": "Estella"})
        self.assertEqual(cc.trim_geocode("[" + body + "]", "candidates")[0]["muniCode"], "31097")

    def test_urls(self):
        self.assertIn("find?q=Calle+Mayor+1%2C+Soria", cc.geocode_url("find|Calle Mayor 1, Soria"))
        self.assertIn("candidates?q=", cc.geocode_url("candidates|x"))
        self.assertTrue(cc.geocode_url("find_id|77|callejero").endswith("find?id=77&type=callejero"))
        self.assertTrue(cc.route_url((-2.03, 42.67), (-1.64, 42.81)).endswith(
            "orig=42.67,-2.03&dest=42.81,-1.64&vehicle=CAR&locale=es"))


class ResumeTest(unittest.TestCase):
    def test_partial_jsonl_and_pending_pairs(self):
        o = (0.0, 0.0)
        h_sites = [(0.1 * (n + 1), 0.0) for n in range(hp.K_HOSPITAL + 1)]  # one more than a batch
        p_sites = [(0.05, 0.0)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "01.jsonl"
            done = [cc.trim_route(o, h_sites[0], json.dumps({"found": "true", "distance": "12000", "time": "600000"})),
                    cc.trim_route(o, h_sites[1], json.dumps({"found": "false"}))]
            path.write_text("".join(json.dumps(r) + "\n" for r in done) + '{"o": [0.0, 0.0], "d": [0.3')  # cut line
            lines = cc.read_jsonl(path)
            self.assertEqual(len(lines), 2)
            routes = cc.routes_of(lines)
            self.assertEqual(routes[hp.pair(o, h_sites[0])], (12000, 600))
            self.assertIsNone(routes[hp.pair(o, h_sites[1])])
            munis = hp.Municipalities([{"geoid": "01001", "name": "Uno", "centre": list(o),
                                        "rings": [[[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]]}])
            pending, geo = cc.pending(munis, h_sites, p_sites, routes, {})
            # the rest of the first batch of hospitals (the first two are cached) and the point
            want = {hp.pair(o, h): "01001" for h in h_sites[2:hp.K_HOSPITAL]} | {hp.pair(o, p_sites[0]): "01001"}
            self.assertEqual((pending, geo), (want, set()))
            # with no road from the capital to its only point, the toponym is asked for
            routes[hp.pair(o, p_sites[0])] = None
            self.assertEqual(cc.pending(munis, h_sites, p_sites, routes, {})[1], {hp.key("candidates", "Uno, Uno")})

    def test_geocoded_of(self):
        lines = [{"k": "find|a", "a": None}, {"k": "candidates|a", "a": [], "err": 500}]
        self.assertEqual(cc.geocoded_of(lines), {"find|a": None, "candidates|a": []})


class CiteTest(unittest.TestCase):
    def test_route_files_are_one_almanac_entry(self):
        files = [{"file": "geocoder.jsonl", "url": cc.GEOCODER, "retrieved": "2026-11-28T10:00:00+00:00",
                  "sha256": "g", "bytes": 10},
                 {"file": "routes/01.jsonl", "url": cc.ROUTER, "retrieved": "2026-11-28T11:00:00+00:00",
                  "sha256": "a", "bytes": 100},
                 {"file": "routes/02.jsonl", "url": cc.ROUTER, "retrieved": "2026-11-29T11:00:00+00:00",
                  "sha256": "b", "bytes": 50}]
        got = cc.CartoCiudadSalud().cite(files)
        self.assertEqual([f["file"] for f in got], ["geocoder.jsonl", "routes/*.jsonl (2)"])
        self.assertEqual((got[1]["url"], got[1]["bytes"], got[1]["retrieved"]),
                         (cc.ROUTER, 150, "2026-11-29T11:00:00+00:00"))
        self.assertEqual(len(got[1]["sha256"]), 64)
        self.assertEqual(core_source.Source.cite(cc.CartoCiudadSalud(), files), files)  # every other source


class ManifestTest(unittest.TestCase):
    """A fetch killed before it records its files leaves routes files out of the manifest: the next one records them."""

    def test_records_unrecorded_and_keeps_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(core_fetch, "RAW", Path(tmp)), \
                mock.patch.object(core_source, "RAW", Path(tmp)):
            src = cc.CartoCiudadSalud()
            routes = src.raw_dir / cc.ROUTES_DIR
            routes.mkdir(parents=True)
            (routes / "01.jsonl").write_text('{"o":[0,0],"d":[1,1],"found":false}\n')
            src._record("routes/01.jsonl", cc.ROUTER)
            first = core_fetch.read_manifest(src.id)["routes/01.jsonl"]
            self.assertEqual(first["bytes"], 36)
            src._record("routes/01.jsonl", cc.ROUTER)  # unchanged: same entry, same retrieved
            self.assertEqual(core_fetch.read_manifest(src.id)["routes/01.jsonl"], first)
            with open(routes / "01.jsonl", "a") as f:
                f.write('{"o":[0,0],"d":[2,2],"found":false}\n')
            src._record("routes/01.jsonl", cc.ROUTER)
            now = core_fetch.read_manifest(src.id)["routes/01.jsonl"]
            self.assertEqual((now["bytes"], now["first_retrieved"]), (72, first["first_retrieved"]))


if __name__ == "__main__":
    unittest.main()

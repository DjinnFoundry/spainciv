"""pipeline/sources/es/adaptecca_cmip6.py: the request list read from the viewer's capabilities, the exported netCDF
(south row first, NaN off the grid) and the interim layout, on files written with tests/test_netcdf.write_nc."""

import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import fetch
from pipeline.sources.es import adaptecca_cmip6 as A
from tests.test_netcdf import write_nc

NAN = float("nan")
LON, LAT = [-4.0, -3.95, -3.9], [36.0, 36.05]  # south first, as the viewer writes them
MODELS = {"t": ["M1_r1i1p1f1_ESD-RegBA", "M2_r1i1p1f1_ESD-RegBA"], "pr": ["M1_r1i1p1f1_deepESD", "M2_r1i1p1f1_deepESD"]}
SMALL = {"SCENARIOS": ["ssp245"], "PERIODS": {"medium_future": "2041-2070"}}


def caps(scenarios=("ssp245",), periods=("medium_future",)) -> dict:
    """A WMS capabilities document (JSON form) with the layers of every variable, nested as the viewer nests them."""
    def layer(name, members=None, hist=False):
        ext = [{"name": "period", "values": ",".join(["reference"] if hist else list(periods) + ["reference", "GWL2"])},
               {"name": "time_filter", "values": ",".join(A.TIME_FILTERS + ["DJF"])},
               {"name": "domain", "values": "canarias,spain"}]
        if members is not None:
            ext.append({"name": "member", "values": ",".join(members + ["average"])})
        return {"Name": name, "extents": ext}

    leaves = []
    for v in A.VARS:
        ms = MODELS["pr" if v == "pr" else "t"]
        leaves.append(layer(f"cmip6/grid/historical/{v}", ms, hist=True))
        for s in scenarios:
            leaves += [layer(f"cmip6/grid/{s}/{v}", ms), layer(f"cmip6/grid/{s}/{v}{A.HATCH}"),
                       layer(f"cmip6/grid/{s}/{A.CONTROL[v]}", ms)]
    return {"Capability": {"Layer": {"Name": None, "layers": [{"Title": "grid", "layers": leaves}]}}}


def value(r: A.Request, i: int) -> float:
    """The fake file's value at point i (0: the south-west corner): point 5 is off the grid everywhere; point 4 is on
    the grid only in the year of the reference ensemble; hatching marks point 1 as no agreement."""
    if i == 5 or (i == 4 and not (r.scenario == "historical" and r.member == "average" and r.time_filter == "year")):
        return NAN
    if r.var.endswith(A.HATCH):
        return 1.0 if i == 1 else 0.0
    base = {"historical": 10.0}.get(r.scenario, 12.0)
    tf = A.TIME_FILTERS.index(r.time_filter)
    return base + i + tf / 100 + (0.5 if r.member and r.member.startswith("M2") else 0)


def export(r: A.Request) -> bytes:
    data = [value(r, i) for i in range(len(LON) * len(LAT))]
    return write_nc(1, [("lon", len(LON)), ("lat", len(LAT))],
                    {"license": ("c", "CC-BY 4.0, https://creativecommons.org/licenses/by/4.0/"),
                     "product_version": ("c", "v2.0"), "date_created": ("c", "2026-11-12 15:47:47+01:00")},
                    [{"name": "lat", "dims": [1], "code": "d", "data": LAT},
                     {"name": "lon", "dims": [0], "code": "d", "data": LON},
                     {"name": r.var, "dims": [1, 0], "code": "f", "data": data, "attrs": {"_FillValue": ("f", [NAN])}}])


class Response(io.BytesIO):
    """urlopen's answer as core.fetch reads it; served from the URL asked (no redirect)."""

    def __init__(self, body: bytes, ctype="application/octet-stream", url=""):
        super().__init__(body)
        self.status, self.headers, self.url = 200, {"Content-Type": ctype, "Content-Length": str(len(body))}, url

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class RequestsTest(unittest.TestCase):
    def test_the_full_request_list(self):
        reqs = A.requests(caps(A.SCENARIOS, list(A.PERIODS)))
        by = lambda f: sum(map(f, reqs))  # noqa: E731
        self.assertEqual(len(reqs), 130 + 1560 + 1248 + 2 * 4 * 2 * 13 + 10)  # 2 models here, 11 in the viewer
        self.assertEqual(by(lambda r: r.member is None), 1248)
        self.assertEqual(by(lambda r: r.scenario == "historical" and r.member == "average"), 130)
        self.assertEqual(len({r.path for r in reqs}), len(reqs))
        # Each variable family takes its own models; hatching has no member and the URL says none.
        pr = {r.member for r in reqs if r.var == "pr" and r.member not in (None, "average")}
        self.assertEqual(pr, set(MODELS["pr"]))
        self.assertNotIn("tasmax", {r.var for r in reqs if r.member not in (None, "average")})
        hatch = next(r for r in reqs if r.member is None)
        self.assertNotIn("DIM_member", hatch.url)
        self.assertIn("LAYERS=cmip6/grid/ssp126/tmean_anom_hatching_simple", hatch.url)
        self.assertTrue(hatch.path.endswith("/all_Jan.nc"))

    def test_models_must_match_across_scenarios(self):
        doc = caps()
        leaf = next(l for l in doc["Capability"]["Layer"]["layers"][0]["layers"] if l["Name"] == "cmip6/grid/ssp245/tmean")
        leaf["extents"][-1]["values"] = "M1_r1i1p1f1_ESD-RegBA,average"
        with mock.patch.multiple(A, **SMALL), self.assertRaisesRegex(ValueError, "other models"):
            A.requests(doc)

    def test_a_missing_period_fails(self):
        with self.assertRaisesRegex(ValueError, "lacks period"):
            A.requests(caps(A.SCENARIOS, ["medium_future"]))


class ExportTest(unittest.TestCase):
    def test_rows_start_in_the_south(self):
        r = A.Request("tmean", "historical", "reference", "average", "Jan", "spain")
        lon, lat, vals = A.read_export(export(r), "tmean")
        self.assertEqual((lon[1], lat[1]), (-3.95, 36.0))
        self.assertEqual((lon[3], lat[3]), (-4.0, 36.05))
        self.assertAlmostEqual(vals[3], 13.0, 5)

    def test_float_noise_is_the_same_grid_and_a_shift_is_not(self):
        # The Canaries' rain files write 27.525 where the temperature files write 27.525000000000006.
        a = ([-18.29999999999999, -18.275], [27.525000000000006, 27.525000000000006])
        self.assertTrue(A.same_grid(a, ([-18.3, -18.275], [27.525, 27.525])))
        self.assertFalse(A.same_grid(a, ([-18.3, -18.25], [27.525, 27.525])))
        self.assertFalse(A.same_grid(a, ([-18.3], [27.525])))

    def test_an_xml_error_or_another_variable_is_refused(self):
        with self.assertRaisesRegex(ValueError, "not a netCDF"):
            A.read_export(b'<?xml version="1.0"?><ServiceExceptionReport/>', "tmean")
        r = A.Request("tmean", "historical", "reference", "average", "Jan", "spain")
        with self.assertRaisesRegex(ValueError, "no \\(lat, lon\\) variable 'pr'"):
            A.read_export(export(r), "pr")


class FetchProcessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch("pipeline.core.source.RAW", self.raw),
                  mock.patch.object(fetch, "OFFLINE", False), mock.patch.object(fetch, "BACKOFF", 0.0),
                  mock.patch.multiple(A, **SMALL), mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)
        self.reqs = {r.url: r for r in A.requests(caps())}
        self.src = A.AdapteccaCmip6()

    def serve(self, bad_url=None):
        def urlopen(req, timeout=None, context=None):
            url = req.full_url
            if url.endswith("format=json"):
                return Response(json.dumps(caps()).encode(), "application/json", url)
            if url == bad_url:  # some WMS servers answer an error with 200 and an XML body
                return Response(b'<?xml version="1.0"?><ServiceExceptionReport/>', "application/xml", url)
            return Response(export(self.reqs[url]), url=url)
        return mock.patch.object(fetch.urllib.request, "urlopen", side_effect=urlopen)

    def test_an_xml_body_is_refused_and_not_cached(self):
        bad = next(u for u, r in self.reqs.items() if r.member is None)
        with self.serve(bad), self.assertRaisesRegex(RuntimeError, "not a netCDF"):
            self.src.fetch()
        self.assertFalse((self.raw / "adaptecca_cmip6" / self.reqs[bad].path).exists())
        self.assertNotIn(self.reqs[bad].path, fetch.read_manifest("adaptecca_cmip6"))

    def test_process_writes_the_interim_layout(self):
        with self.serve():
            self.src.fetch()
        out = self.src.process()
        self.assertEqual(len(out["_files"]), len(self.reqs) + 1)
        self.assertEqual(out["vintage"], "Escenarios-PNACC 2024 · visor AdapteCCa v2.0 (2026-11-12)")
        self.assertEqual(out["members"]["pr"], MODELS["pr"])
        spain = out["regions"]["spain"]
        # Point 5 is off the grid everywhere and left out; point 4 is kept (a value in one file) with nulls elsewhere.
        self.assertEqual(len(spain["lon"]), 5)
        self.assertEqual((spain["lon"][4], spain["lat"][4]), (-3.95, 36.05))
        self.assertEqual(spain["ref"]["tmean"][2], [round(12 + k / 100, 2) for k in range(13)])
        self.assertEqual(spain["ref"]["tmean"][4][:12], [None] * 12)
        self.assertEqual(spain["fut"]["ssp245"]["medium_future"]["pr"][0][6], 12.06)
        self.assertEqual(spain["hatch"]["ssp245"]["medium_future"]["tasminNa20"][:2], ["0" * 13, "1" * 13])
        self.assertEqual(spain["hatch"]["ssp245"]["medium_future"]["tmean"][4], "." * 13)
        m2 = spain["members"]["tmean"]["M2_r1i1p1f1_ESD-RegBA"]
        self.assertEqual((m2["ref"][0], m2["ssp245"]["medium_future"][0]), (10.62, 12.62))
        self.assertEqual(sorted(spain["control"]), sorted(f"{a}_{tf}" for a in A.CONTROL.values()
                                                          for tf in A.CONTROL_FILTERS))
        self.assertNotIn("control", out["regions"]["canarias"])
        self.assertEqual(out["regions"]["canarias"]["spacing_km"], 2.78)

    def test_rain_keeps_four_decimals_and_the_rest_two(self):
        # 0.0041 mm a day is a dry August in the south-east: two decimals would store it as 0.0
        self.assertEqual((A._r(0.00412, "pr"), A._r(0.00412, "tmean"), A._r(21.456, "tasminNa20")), (0.0041, 0.0, 21.46))
        self.assertIsNone(A._r(NAN, "pr"))


if __name__ == "__main__":
    unittest.main()

"""The INSPIRE Buildings parser (pipeline/sources/es/inspire_bu.py) on made-up GML in each source's dialect, written
into temporary zips: footprints in every CRS and axis order, the date tag of each source, undated and ruined buildings,
holes, the residential split, the lattice, and the fetch's check that every download is a zip (DECISIONS A376, F292)."""

import math
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.core import fetch
from pipeline.core.geo import lonlat_scale
from pipeline.core.source import SourceInfo
from pipeline.core.utm import lonlat_to_utm
from pipeline.sources.es import inspire_bu as bu
from pipeline.sources.es.catastro_inspire import OFFICE_PROVINCE, office_zips

W, H = 20.0, 10.0  # the made-up building: 20 m east-west by 10 m north-south


def square(lon, lat, epsg, w=W, h=H):
    """The ring of a w × h m rectangle centred on (lon, lat), as a posList in the CRS and axis order of `epsg`."""
    zone, swap = bu.CRS[epsg]
    if zone:
        cx, cy = lonlat_to_utm(lon, lat, zone)
        pts = [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
    else:
        kx, ky = lonlat_scale(lat)
        dx, dy = w / 2 / (kx * 1000), h / 2 / (ky * 1000)
        pts = [(lon - dx, lat - dy), (lon + dx, lat - dy), (lon + dx, lat + dy), (lon - dx, lat + dy)]
    pts.append(pts[0])
    return " ".join(f"{b} {a}" if swap else f"{a} {b}" for a, b in pts)


def ring(kind, pos):
    return f"<gml:{kind}>\n<gml:LinearRing>\n<gml:posList srsDimension=\"2\">{pos}</gml:posList>\n</gml:LinearRing>\n</gml:{kind}>\n"


def catastro(pos_rings, begin="1965", end="2001", use="1_residential", condition="functional", dwellings=4, ref="X",
             official=None):
    """A building as the Catastro writes it (bu-ext2d 2.0): text values, beginning and end, and, when given, its
    officialArea (gross floor area, m²)."""
    area = ("<bu-ext2d:officialArea>\n<bu-ext2d:OfficialArea>\n<bu-ext2d:officialAreaReference>grossFloorArea"
            f"</bu-ext2d:officialAreaReference>\n<bu-ext2d:value uom=\"m2\">{official}</bu-ext2d:value>\n"
            "</bu-ext2d:OfficialArea>\n</bu-ext2d:officialArea>\n") if official is not None else ""
    date = lambda y: f"{y}-01-01T00:00:00" if y else "--01-01T00:00:00"
    patches = "".join(f"<gml:PolygonPatch>\n{''.join(ring(k, p) for k, p in rings)}</gml:PolygonPatch>\n" for rings in pos_rings)
    return f"""<gml:featureMember>
<bu-ext2d:Building gml:id="ES.SDGC.BU.{ref}">
<bu-core2d:conditionOfConstruction>{condition}</bu-core2d:conditionOfConstruction>
<bu-core2d:dateOfConstruction>
<bu-core2d:DateOfEvent>
<bu-core2d:beginning>{date(begin)}</bu-core2d:beginning>
<bu-core2d:end>{date(end)}</bu-core2d:end>
</bu-core2d:DateOfEvent>
</bu-core2d:dateOfConstruction>
<bu-ext2d:geometry><bu-core2d:BuildingGeometry><bu-core2d:geometry><gml:Surface><gml:patches>
{patches}</gml:patches></gml:Surface></bu-core2d:geometry></bu-core2d:BuildingGeometry></bu-ext2d:geometry>
<bu-ext2d:currentUse>{use}</bu-ext2d:currentUse>
<bu-ext2d:numberOfDwellings>{dwellings}</bu-ext2d:numberOfDwellings>
{area}</bu-ext2d:Building>
</gml:featureMember>
"""


def foral(pos, tag, year, uses=(("residential", None),), condition="functional", dwellings=None, demolished=None):
    """A building as the foral cadastres write it (bu-base 4.0): codelist links, one date tag; Bizkaia's
    dateOfDemolition repeats the tags."""
    use_xml = "".join(
        f"""<bu-base:currentUse><bu-base:CurrentUse>
<bu-base:currentUse xlink:href="http://inspire.ec.europa.eu/codelist/CurrentUseValue/{u}" xlink:title="{u}"/>
{f'<bu-base:percentage>{p}</bu-base:percentage>' if p is not None else '<bu-base:percentage xsi:nil="true"/>'}
</bu-base:CurrentUse></bu-base:currentUse>
""" for u, p in uses)
    dw = f"<bu-base:numberOfDwellings>{dwellings}</bu-base:numberOfDwellings>" if dwellings is not None else \
        '<bu-base:numberOfDwellings xsi:nil="true" nilReason="other:unpopulated" />'
    demo = (f"<bu-base:dateOfDemolition><bu-base:DateOfEvent><bu-base:{tag}>{demolished}-12-31T00:00:00</bu-base:{tag}>"
            "</bu-base:DateOfEvent></bu-base:dateOfDemolition>" if demolished else "")
    date = f"<bu-base:{tag}>{year}-12-31T00:00:00</bu-base:{tag}>" if year else f'<bu-base:{tag} xsi:nil="true"/>'
    return f"""<gml:featureMember>
<bu-core2d:Building gml:id="ES.F.BU.1">
<bu-base:conditionOfConstruction xlink:href="http://inspire.ec.europa.eu/codelist/ConditionOfConstructionValue/{condition}" xlink:title="{condition}"/>
<bu-base:dateOfConstruction>
<bu-base:DateOfEvent>
{date}
</bu-base:DateOfEvent>
</bu-base:dateOfConstruction>
{demo}
{use_xml}{dw}
<bu-core2d:geometry2D><bu-base:BuildingGeometry2D><bu-base:geometry>
<gml:Polygon srsName="x">
{ring('exterior', pos)}</gml:Polygon>
</bu-base:geometry></bu-base:BuildingGeometry2D></bu-core2d:geometry2D>
</bu-core2d:Building>
</gml:featureMember>
"""


def gml(features):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<gml:FeatureCollection>\n' + "".join(features)
            + "</gml:FeatureCollection>\n").encode()


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def scan(self, members: dict[str, bytes], d, member=r"\.gml$", province="28", max_year=2026):
        path = Path(self.tmp.name) / f"z{len(list(Path(self.tmp.name).iterdir()))}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, body in members.items():
                z.writestr(name, body)
        return bu.scan_zip((path, member, d, province, max_year))

    def one(self, t):
        """The one lattice cell of a tally: (key, {year: [res, other, n]})."""
        self.assertEqual(len(t["cells"]), 1, t["cells"])
        return next(iter(t["cells"].items()))

    def test_the_catastro_in_each_of_its_crs(self):
        for epsg, (lon, lat) in {25829: (-8.5446, 42.8805), 25830: (-3.7038, 40.4168), 25831: (2.1734, 41.3851),
                                 32628: (-15.4134, 28.1248)}.items():
            with self.subTest(epsg=epsg):
                t = self.scan({"A.ES.SDGC.BU.28079.building.gml": gml([catastro([[("exterior", square(lon, lat, epsg))]])]),
                               "A.ES.SDGC.BU.28079.buildingpart.gml": gml([catastro([[("exterior", square(lon, lat, epsg))]])])},
                              bu.dialect("beginning", epsg), member=r"\.building\.gml$")
                key, years = self.one(t)
                self.assertEqual(key, bu.lattice_key(lon, lat))
                self.assertEqual(list(years), [1965])  # the oldest unit, not the newest (2001)
                self.assertAlmostEqual(years[1965][0], W * H, delta=0.01)
                self.assertEqual((years[1965][1], years[1965][2]), (0, 1))
                self.assertEqual(t["dwellings"], {"28": [4, 4]})

    def test_the_foral_dialects(self):
        lon, lat = -1.6432, 42.8125
        cases = {"navarra": (bu.dialect("beginning", 4258), "beginning"), "bizkaia": (bu.dialect("end", 4258), "end"),
                 "araba": (bu.dialect("anyPoint", 4258), "anyPoint")}
        for name, (d, tag) in cases.items():
            with self.subTest(name):
                t = self.scan({"x.gml": gml([foral(square(lon, lat, 4258), tag, 1972, dwellings=3, demolished=1999)])}, d)
                key, years = self.one(t)
                self.assertEqual(key, bu.lattice_key(lon, lat))
                self.assertEqual(list(years), [1972])  # the dateOfDemolition after it is not read
                self.assertAlmostEqual(years[1972][0], W * H, delta=W * H * 0.005)

    def test_lat_lon_order_is_read_as_such(self):
        d = bu.dialect("end", 4258)
        rings = [(True, [float(v) for v in square(-2.9253, 43.2630, 4258).split()])]
        _, lon, lat = bu.footprint(rings, d)
        self.assertAlmostEqual(lon, -2.9253, places=6)
        self.assertAlmostEqual(lat, 43.2630, places=6)

    def test_undated_ruined_and_bad_years(self):
        lon, lat = -3.7038, 40.4168
        pos = [[("exterior", square(lon, lat, 25830))]]
        t = self.scan({"a.building.gml": gml([catastro(pos, begin=None, end=None), catastro(pos, condition="ruin"),
                                              catastro(pos, begin="2031"), catastro(pos, begin="0001"),
                                              catastro(pos, begin="1850", use="3_industrial", dwellings=0)])},
                      bu.dialect("beginning", 25830))
        _, years = self.one(t)
        self.assertEqual(sorted(years), [0, bu.FROM])  # undated kept as year 0; 1850 counts as 1900
        self.assertEqual(t["left_out"], {"no_year": 1, "bad_year": 2, "ruin": 1, "no_geometry": 0, "not_a_building": 0})
        self.assertEqual(years[bu.FROM][:2], [0, years[bu.FROM][1]])  # industrial: all other
        self.assertEqual(t["dwellings"], {"28": [0, 0]})  # the undated one's 4 dwellings are not in the check

    def test_what_is_not_a_building_is_left_out(self):
        """The shapes the review found on the map, made up at their size (E710): Arcos de la Frontera's reservoir
        (2P53006M01ARCO, 208.7 ha, officialArea 0), a whole rustic parcel of Cabrejas del Pinar filed around a 94 m²
        building (182 ha), Lorca's 309 ha polygon around 500 m² of floor, Morón's air base (51.6 ha in 23 polygons
        under 10 ha each, with 163 ha of floor area), and two that stay: a nuclear plant's building (a BICE of
        another group) and one whose footprint is 1.9 times its floor area."""
        lon, lat = -3.7038, 40.4168
        side = lambda ha: math.sqrt(ha * 1e4)
        big = lambda ha: square(lon, lat, 25830, side(ha), side(ha))
        t = self.scan({"a.building.gml": gml([
            catastro([[("exterior", big(208.7))]], ref="2P53006M01ARCO", use="", official=0),
            catastro([[("exterior", big(182))]], ref="42039A00100001", use="2_agriculture", official=94),
            catastro([[("exterior", big(309))]], ref="4723001XG0747S", use="4_3_publicServices", official=500),
            catastro([[("exterior", big(51.6 / 23))]] * 23, ref="8866501TG6186N", use="3_industrial",
                     official=1_629_796),
            catastro([[("exterior", square(lon, lat, 25830))]], ref="1N43164M01CNV1", use="3_industrial", official=900),
            catastro([[("exterior", square(lon, lat, 25830))]], ref="1525501YM2612N", official=W * H * 1.9),
        ])}, bu.dialect("beginning", 25830))
        self.assertEqual(t["left_out"]["not_a_building"], 4)
        _, years = self.one(t)
        self.assertEqual(years[1965][2], 2)
        self.assertAlmostEqual(sum(years[1965][:2]), 2 * W * H, delta=0.01)

    def test_the_size_limit_holds_for_sources_without_an_official_area(self):
        lon, lat = -1.6432, 42.8125
        t = self.scan({"x.gml": gml([foral(square(lon, lat, 4258, 320, 320), "beginning", 1972),
                                     foral(square(lon, lat, 4258, 310, 310), "beginning", 1972)])},
                      bu.dialect("beginning", 4258))
        self.assertEqual((t["left_out"]["not_a_building"], t["buildings"]), (1, 1))  # 10.24 ha out, 9.61 ha in

    def test_the_catastro_dialect_reads_beginning_not_end(self):
        feat = catastro([[("exterior", square(-3.7, 40.4, 25830))]], begin="1965", end="2001").encode()
        self.assertEqual(bu.year_of(feat, bu.dialect("beginning", 25830).date, 2026), 1965)
        self.assertEqual(bu.year_of(feat, "end", 2026), 2001)

    def test_multi_patch_with_a_hole_is_exact(self):
        sq = lambda x0, y0, s: f"{x0} {y0} {x0 + s} {y0} {x0 + s} {y0 + s} {x0} {y0 + s} {x0} {y0}"
        x, y = 440000.0, 4474000.0
        pos = [[("exterior", sq(x, y, 10)), ("interior", sq(x + 2, y + 2, 2))], [("exterior", sq(x + 20, y, 5))]]
        t = self.scan({"a.building.gml": gml([catastro(pos)])}, bu.dialect("beginning", 25830))
        _, years = self.one(t)
        self.assertEqual(years[1965][0], 100 - 4 + 25)

    def test_residential_split_by_percentage_else_evenly(self):
        pos = square(-2.0, 43.3, 4258)
        d = bu.dialect("end", 4258)
        t = self.scan({"x.gml": gml([foral(pos, "end", 1980, uses=(("commerceAndServices", 16), ("collectiveResidence", 74)))])}, d)
        _, years = self.one(t)
        self.assertAlmostEqual(years[1980][0] / (W * H), 74 / 90, places=4)
        t = self.scan({"x.gml": gml([foral(pos, "end", 1980, uses=(("industrial", None), ("residential", None)))])}, d)
        _, years = self.one(t)
        self.assertAlmostEqual(years[1980][0] / (W * H), 0.5, places=4)

    def test_lattice_key_and_centre(self):
        self.assertEqual(bu.lattice_key(-3.7001, 40.4001), f"{math.floor(-3.7001 / 0.002)},{math.floor(40.4001 / 0.002)}")
        lon, lat = bu.lattice_centre(bu.lattice_key(-3.7001, 40.4001))
        self.assertLess(abs(lon + 3.7001), bu.LATTICE)
        self.assertLess(abs(lat - 40.4001), bu.LATTICE)

    def test_packed_and_merged(self):
        a, b = bu.new_tally(), bu.new_tally()
        a["cells"] = {"1,2": {1960: [10.4, 0.2, 1]}}
        b["cells"] = {"1,2": {1960: [0.3, 0, 1], 0: [5, 5, 2]}, "3,4": {2000: [1, 1, 1]}}
        b["dwellings"] = {"28": [1, 2]}
        m = bu.packed(bu.merge(a, b))
        self.assertEqual(m["cells"], {"1,2": [0, 5, 5, 2, 1960, 11, 0, 2], "3,4": [2000, 1, 1, 1]})
        self.assertEqual(m["dwellings"], {"28": [1, 2]})

    def test_a_feature_cut_by_a_read_is_whole(self):
        body = gml([catastro([[("exterior", square(-3.7, 40.4, 25830))]])] * 3)
        import io
        feats = list(bu.features(io.BytesIO(body), chunk=37))
        self.assertEqual(len(feats), 3)
        self.assertTrue(all(f.count(b"<bu-ext2d:Building ") == 1 for f in feats))


class FeedTest(unittest.TestCase):
    def test_office_feed_entries_and_links(self):
        feed = """<?xml version="1.0" encoding="ISO-8859-1"?><feed>
<entry><title> 38008-BREÑA ALTA buildings</title>
<link rel="enclosure" href="https://www.catastro.hacienda.gob.es/INSPIRE/Buildings/38/38008-BREÑA ALTA/A.ES.SDGC.BU.38008.zip" type="application/atom+xml" hreflang="en" />
<category term="http://www.opengis.net/def/crs/EPSG/0/32628"  label="WGS84"/></entry></feed>""".encode("latin-1")
        self.assertEqual(office_zips(feed), [("https://www.catastro.hacienda.gob.es/INSPIRE/Buildings/38/38008-BREÑA ALTA/"
                                              "A.ES.SDGC.BU.38008.zip", 32628)])
        self.assertEqual(bu.quote(office_zips(feed)[0][0]), "https://www.catastro.hacienda.gob.es/INSPIRE/Buildings/38/"
                         "38008-BRE%C3%91A%20ALTA/A.ES.SDGC.BU.38008.zip")
        top = b'<feed><link href="http://www.catastro.hacienda.gob.es/INSPIRE/buildings/02/ES.SDGC.bu.atom_02.xml"/></feed>'
        self.assertEqual(bu.links(top, r"atom_\d\d\.xml$"),
                         ["https://www.catastro.hacienda.gob.es/INSPIRE/buildings/02/ES.SDGC.bu.atom_02.xml"])
        self.assertEqual(OFFICE_PROVINCE["55"], "51")  # Ceuta's office

    def test_vintage(self):
        self.assertEqual(bu.vintage("2026-08-21"), "datos del 21 de agosto de 2026")


class Toy(bu.BuildingsSource):
    info = SourceInfo(id="toy_bu", title="t", publisher="p", homepage="https://example.org/feed.xml", license="l",
                      description="d")

    def zips(self, force=False):
        return [("https://example.org/a b.zip", "a.zip", "28", bu.dialect("beginning", 25830)),
                ("https://example.org/b.zip", "b.zip", "28", bu.dialect("beginning", 25830))]


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raw = Path(self.tmp.name)
        for p in (mock.patch.object(fetch, "RAW", self.raw), mock.patch("pipeline.core.source.RAW", self.raw)):
            p.start()
            self.addCleanup(p.stop)

    def test_an_html_page_instead_of_a_zip_is_discarded_and_fails(self):
        calls = {}

        def fake_many(source_id, items, **kw):
            calls.update(items=items, **kw)
            for url, rel in items:
                body = b"<html>no</html>" if rel == "b.zip" else b"PK\x03\x04"
                (self.raw / source_id / rel).write_bytes(body)
                fetch._record(source_id, {rel: fetch._entry(url, "x", len(body))})
            return []

        with mock.patch.object(bu, "download_many", fake_many), \
                mock.patch.object(bu.shutil, "disk_usage", return_value=mock.Mock(free=100e9)):  # whatever this disk has
            with self.assertRaisesRegex(RuntimeError, "not zips"):
                Toy().fetch()
        self.assertEqual(calls["items"][0][0], "https://example.org/a%20b.zip")
        self.assertEqual((calls["delay"], calls["cafile"]), (bu.DELAY, None))
        self.assertTrue((self.raw / "toy_bu" / "a.zip").exists())
        self.assertFalse((self.raw / "toy_bu" / "b.zip").exists())
        self.assertEqual(sorted(fetch.read_manifest("toy_bu")), ["a.zip"])

    def test_too_little_disk_stops_the_fetch_before_any_download(self):
        with mock.patch.object(bu.shutil, "disk_usage", return_value=mock.Mock(free=2e9)), \
                mock.patch.object(bu, "download_many") as many:
            with self.assertRaisesRegex(RuntimeError, "GB free"):
                Toy().fetch()
        many.assert_not_called()

    def test_cite_groups_the_zips(self):
        files = [{"file": "feed.xml", "sha256": "a", "bytes": 1, "retrieved": "1"}] + [
            {"file": f"{k}.zip", "sha256": str(k), "bytes": 10, "retrieved": str(k)} for k in range(3)]
        cited = Toy().cite(files)
        self.assertEqual(len(cited), 2)
        self.assertEqual(cited[1]["file"], "*.zip (3)")
        self.assertEqual(cited[1]["bytes"], 30)


if __name__ == "__main__":
    unittest.main()

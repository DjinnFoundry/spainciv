"""The three solar eclipses that cross Spain in 2026, 2027 and 2028, from Fred Espenak's NASA Eclipse Web Site
(eclipse.gsfc.nasa.gov, Goddard Space Flight Center): for each one, its polynomial Besselian elements and the table of
its central path (DECISIONS F168).

The elements page gives, for t in hours from t0 (Terrestrial Dynamical Time), the cubic polynomials of the shadow axis
x, y, the Sun's declination d, the radii l1 (penumbra) and l2 (umbra) and the hour angle mu, the tangents of the
shadow cones' angles, ΔT (TDT − UT, seconds), the hours over which the fit holds, gamma, the magnitude and the instant
of greatest eclipse with its place, path width and central duration. pipeline/build/besselian.py evaluates them for
each hex. The path table gives the northern and southern limits and the central line every two minutes; the rows
marked "Limits" (the path's sunrise and sunset ends) are left out. Tests compare the hex circumstances with both.

NASA material is not under copyright; the site asks for the credit ACKNOWLEDGEMENT
(https://eclipse.gsfc.nasa.gov/SEpubs/copyright.html), and each elements page for ELEMENTS_CREDIT, which process()
requires to find on the page.
"""

from __future__ import annotations

import html
import re

from ...core.source import Source, SourceInfo

BASE = "https://eclipse.gsfc.nasa.gov"
# id (the date), NASA's page stem
ECLIPSES = [("2026-08-12", "SE2026Aug12T"), ("2027-08-02", "SE2027Aug02T"), ("2028-01-26", "SE2028Jan26A")]
COPYRIGHT_URL = f"{BASE}/SEpubs/copyright.html"
ACKNOWLEDGEMENT = ("Eclipse predictions courtesy of Fred Espenak, NASA/Goddard Space Flight Center, from "
                   "eclipse.gsfc.nasa.gov")
ELEMENTS_CREDIT = "Eclipse Predictions by Fred Espenak, NASA's GSFC"
# The copyright page's wording of ACKNOWLEDGEMENT, for any of a map, figure, table or prediction
COPYRIGHT_TEXT = "Eclipse map/figure/table/predictions courtesy of Fred Espenak, NASA/Goddard Space Flight Center, from eclipse.gsfc.nasa.gov"
KINDS = {"Total": "total", "Annular": "annular"}


def elements_url(stem: str) -> str:
    return f"{BASE}/SEbeselm/SEbeselm2001/{stem}beselm.html"


def path_url(stem: str) -> str:
    return f"{BASE}/SEpath/SEpath2001/{stem}path.html"


def files() -> dict[str, str]:
    """Raw file name → URL: two pages per eclipse and the copyright page."""
    out = {}
    for _, stem in ECLIPSES:
        out[f"{stem}beselm.html"] = elements_url(stem)
        out[f"{stem}path.html"] = path_url(stem)
    return out | {"copyright.html": COPYRIGHT_URL}


def plain(page: str) -> str:
    """The page as text: tags dropped, entities decoded (&Delta; → Δ, &#402; → ƒ, &#176; → °)."""
    return html.unescape(re.sub(r"<[^>]+>", "", page))


def hms(text: str) -> float:
    h, m, s = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def angle(deg: str, minutes: str, hemi: str) -> float:
    """Degrees and decimal minutes, negative to the south and west."""
    v = int(deg) + float(minutes) / 60
    return round(-v if hemi in "SW" else v, 5)


def duration(text: str) -> float:
    """'06m22.6s' → 382.6 seconds."""
    m = re.fullmatch(r"(\d+)m(\d+(?:\.\d+)?)s", text)
    if not m:
        raise ValueError(f"not a duration: {text!r}")
    return int(m.group(1)) * 60 + float(m.group(2))


def _need(pattern: str, text: str, what: str) -> re.Match:
    m = re.search(pattern, text)
    if not m:
        raise ValueError(f"NASA elements page: no {what}")
    return m


def parse_elements(page: str) -> dict:
    """An elements page → {kind, t0_tdt, dt_s, valid, x, y, d, l1, l2, mu, tan_f1, tan_f2, gamma, magnitude,
    greatest: {ut_s, lat, lon, duration_s, path_km}}. The polynomials as the page gives them (x, y: four terms; d, l1,
    l2: three; mu: two); ut_s in seconds from 00:00 UT of the day."""
    text = plain(page)
    if ELEMENTS_CREDIT not in re.sub(r"\s+", " ", text):
        raise ValueError(f"NASA elements page without its credit «{ELEMENTS_CREDIT}»")
    kind = KINDS[_need(r"Besselian Elements for the (Total|Annular) Solar Eclipse", text, "eclipse type").group(1)]
    t0 = _need(r"Polynomial Besselian Elements for:.*?(\d\d:\d\d:\d\d(?:\.\d)?) TDT\s+\(=t0\)", text, "t0")
    rows: dict[int, list[float]] = {}
    for m in re.finditer(r"^\s*([0-3])((?:\s+-?\d+\.\d+){2,6})\s*$", text, re.M):
        rows.setdefault(int(m.group(1)), [float(v) for v in m.group(2).split()])
    if sorted(rows) != [0, 1, 2, 3] or [len(rows[n]) for n in range(4)] != [6, 6, 5, 2]:
        raise ValueError(f"NASA elements page: unexpected polynomial table {rows}")
    col = lambda k, n: [rows[i][k] for i in range(n)]  # noqa: E731
    f1 = _need(r"Tan ƒ1 = (\d\.\d+)", text, "tan f1")
    f2 = _need(r"Tan ƒ2 = (\d\.\d+)", text, "tan f2")
    valid = _need(r"valid over the period\s+(\d+\.\d+) ≤ t0 ≤ (\d+\.\d+) TDT", text, "validity window")
    dt = _need(r"ΔT =\s+(-?\d+\.\d+) s", text, "ΔT")
    gamma = _need(r"Gamma =\s+(-?\d\.\d+)", text, "gamma")
    mag = _need(r"Eclipse Magnitude =\s+(\d\.\d+)", text, "magnitude")
    ge = _need(r"Greatest Eclipse:\s+Time =\s+(\d\d:\d\d:\d\d\.\d) UT\s+Lat =\s*(\d+)°(\d+\.\d)'([NS])\s+"
               r"Long =\s*(\d+)°(\d+\.\d)'([EW])", text, "greatest eclipse")
    ge_rest = text[ge.end():]
    width = _need(r"Path Width =\s+(\d+\.\d) km", ge_rest, "path width")
    dur = _need(r"Central Duration =\s+(\d+m\d+\.\ds)", ge_rest, "central duration")
    return {
        "kind": kind, "t0_tdt": round(hms(t0.group(1)) / 3600, 6), "dt_s": float(dt.group(1)),
        "valid": [float(valid.group(1)), float(valid.group(2))],
        "x": col(0, 4), "y": col(1, 4), "d": col(2, 3), "l1": col(3, 3), "l2": col(4, 3), "mu": col(5, 2),
        "tan_f1": float(f1.group(1)), "tan_f2": float(f2.group(1)),
        "gamma": float(gamma.group(1)), "magnitude": float(mag.group(1)),
        "greatest": {"ut_s": hms(ge.group(1)), "lat": angle(*ge.group(2, 3, 4)), "lon": angle(*ge.group(5, 6, 7)),
                     "duration_s": duration(dur.group(1)), "path_km": float(width.group(1))},
    }


POINT = r"(?:(\d+) (\d+\.\d)([NS]) (\d+) (\d+\.\d)([EW])|-\s+-)"
PATH_ROW = re.compile(r"^\s*(\d\d:\d\d)" + rf"\s+{POINT}" * 3
                      + r"\s+\d\.\d+\s+\d+\s+\d+\s+\d+\s+(\d+m\d+\.\ds)\s*$", re.M)


def parse_path(page: str) -> list[dict]:
    """A path table → [{ut_s, north: [lat, lon] | None, south, central, duration_s}], one row every two minutes (UT);
    a limit off the Earth (its end at sunrise or sunset) is None. The 'Limits' rows do not match and are left out."""
    out = []
    for m in PATH_ROW.finditer(plain(page)):
        g = m.groups()
        h, mi = g[0].split(":")
        pts = [None if g[1 + 6 * k] is None else [angle(*g[1 + 6 * k:4 + 6 * k]), angle(*g[4 + 6 * k:7 + 6 * k])]
               for k in range(3)]
        out.append({"ut_s": int(h) * 3600 + int(mi) * 60, "north": pts[0], "south": pts[1], "central": pts[2],
                    "duration_s": duration(g[19])})
    if not out:
        raise ValueError("NASA path table: no rows")
    return out


class NasaEclipses(Source):
    info = SourceInfo(
        id="nasa_eclipses",
        title="NASA Eclipse Web Site: Besselian elements and path tables of the solar eclipses of 12 August 2026, "
        "2 August 2027 and 26 January 2028",
        publisher="Fred Espenak, NASA Goddard Space Flight Center (eclipse.gsfc.nasa.gov)",
        homepage=f"{BASE}/solar.html",
        license="NASA material, not under copyright (https://eclipse.gsfc.nasa.gov/SEpubs/copyright.html). "
        + ACKNOWLEDGEMENT + ".",
        description="For each eclipse, the polynomial Besselian elements (the Moon's shadow on the fundamental plane "
        "over six hours, VSOP87/ELP2000-85 ephemerides, with the ΔT NASA assumed) and the table of the central path "
        "every two minutes. The map works out each hex's contacts, maximum, covered share of the Sun and central "
        "duration from the elements, at the hex's centre at sea level; the path table and the instant of greatest "
        "eclipse check that calculation.",
        used_for=["Solar eclipses lens: the eclipses of 2026, 2027 and 2028 hex by hex"],
    )

    def fetch(self, force=False):
        for name, url in files().items():
            self.download(url, name, force=force)

    def process(self):
        out = []
        for eid, stem in ECLIPSES:
            el = parse_elements((self.raw_dir / f"{stem}beselm.html").read_text(encoding="utf-8", errors="replace"))
            path = parse_path((self.raw_dir / f"{stem}path.html").read_text(encoding="utf-8", errors="replace"))
            out.append({"id": eid, **el, "path": path})
        copyright_page = plain((self.raw_dir / "copyright.html").read_text(encoding="utf-8", errors="replace"))
        if COPYRIGHT_TEXT not in re.sub(r"\s+", " ", copyright_page):
            raise ValueError("NASA copyright page: the credit line changed")
        return {"eclipses": out, "acknowledgement": ACKNOWLEDGEMENT, "vintage": "NASA Eclipse Web Site (Espenak)",
                "_files": sorted(files())}

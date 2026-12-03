"""The circumstances of the eclipses of 2026, 2027 and 2028 in each of Spain's 8,131 municipalities, as the Instituto
Geográfico Nacional publishes them from the Observatorio Astronómico Nacional's calculations ("Eclipses visibles en
España 2026, 2027 y 2028", eclipses.ign.es). Used only as a check of pipeline/build/besselian.py: no hex value or
tooltip comes from it; the panel's fold quotes IGN's duration at the place of the longest central phase and the
comparison's results (DECISIONS F168, E456).

Each page holds one HTML table, a row per municipality: name, province, a link to its infographic whose file name
starts with the INE code (``infografia/01001_…jpg``), the local clock times of the start, the start of totality or
annularity, the maximum, the end of the central phase and the end, the magnitude, and the Sun's altitude and azimuth
at the maximum. A time the Sun does not reach reads «Puesta de Sol a las HH:MM:SS» (the sunset, kept as `set`) or
«Sol por debajo del horizonte». In central rows the magnitude is the ratio of the Moon's diameter to the Sun's. IGN
computes at the town hall with its height above sea level («condiciones de observación»).

process() turns the clock times into seconds from 00:00 UTC of the day with the offsets in force on each date
(OFFSETS: summer time in August, standard time in January; the Canaries an hour behind).

Licence (https://eclipses.ign.es/aviso-legal.html): reuse allowed, commercial or not, citing CITATION and the date of
the information, the site's last update (UPDATED).
"""

from __future__ import annotations

import html
import re

from ...core.source import Source, SourceInfo

BASE = "https://eclipses.ign.es"
# eclipse id → IGN page
PAGES = {
    "2026-08-12": "eclipse-total-sol-de-12-de-agosto-2026.html",
    "2027-08-02": "eclipse-total-sol-de-2-de-agosto-2027.html",
    "2028-01-26": "eclipse-anular-sol-de-26-de-enero-2028.html",
}
CANARIES = ("35", "38")  # province codes
OFFSETS = {"2026-08-12": (2, 1), "2027-08-02": (2, 1), "2028-01-26": (1, 0)}  # hours ahead of UTC: (rest, Canaries)
CITATION = "© Observatorio Astronómico Nacional. Instituto Geográfico Nacional, 2025"
UPDATED = "noviembre de 2025"
PHASES = ("c1", "c2", "max", "c3", "c4")
# IGN sometimes drops a leading zero («Puesta de Sol a las 21:3:00» in Almería, 2026: 21:03, the sunset there)
CLOCK = re.compile(r"^\d{1,2}:\d{1,2}:\d{1,2}$")
SUNSET = re.compile(r"Puesta de Sol a las (\d{1,2}:\d{1,2}:\d{1,2})")
BELOW = "Sol por debajo del horizonte"


def _cells(row: str) -> list[str]:
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


def utc_seconds(clock: str, offset_h: int) -> int:
    h, m, s = (int(v) for v in clock.split(":"))
    return h * 3600 + m * 60 + s - offset_h * 3600


def parse(page: str, eclipse: str) -> dict[str, dict]:
    """INE code → {name, province, c1, c2, max, c3, c4, set, mag, alt}: the times in seconds from 00:00 UTC, None when
    the cell is empty or the Sun is down; `set` the sunset IGN gives in place of a time, else None; `mag` as IGN
    writes it (central rows: the diameter ratio). A municipality twice raises."""
    rest, canaries = OFFSETS[eclipse]
    out: dict[str, dict] = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        code = re.search(r"infografia/(\d{5})_", row)
        cells = _cells(row)
        if not code or len(cells) < 11:
            continue
        ine = code.group(1)
        if ine in out:
            raise ValueError(f"IGN {eclipse}: municipality {ine} twice")
        offset = canaries if ine[:2] in CANARIES else rest
        rec = {"name": cells[0], "province": cells[1], "set": None}
        for k, v in zip(PHASES, cells[3:8]):
            rec[k] = utc_seconds(v, offset) if CLOCK.match(v) else None
            if (s := SUNSET.search(v)) and rec["set"] is None:
                rec["set"] = utc_seconds(s.group(1), offset)
            elif v and not CLOCK.match(v) and not s and v != BELOW:
                raise ValueError(f"IGN {eclipse} {ine}: unexpected cell {v!r}")
        rec["mag"] = float(cells[8].replace(",", ".")) if cells[8] else None
        rec["alt"] = int(cells[9]) if re.fullmatch(r"-?\d+", cells[9]) else None
        out[ine] = rec
    if not out:
        raise ValueError(f"IGN {eclipse}: no rows")
    return out


class IgnEclipses(Source):
    info = SourceInfo(
        id="ign_eclipses",
        title="Eclipses visibles en España 2026, 2027 y 2028: circumstances in each municipality",
        publisher="Instituto Geográfico Nacional, from the calculations of the Observatorio Astronómico Nacional",
        homepage=f"{BASE}/",
        license="Reuse allowed for any purpose, citing the source and the date (https://eclipses.ign.es/aviso-legal.html): "
        + CITATION + ". Last updated " + "November 2025.",
        description="For each municipality and eclipse, the local clock times of the contacts and of the maximum, the "
        "magnitude and the Sun's altitude, computed at the town hall with its height. Used only to check the map's own "
        "calculation from NASA's elements. No hex value or tooltip comes from it; the panel's fold quotes IGN's duration at "
        "the place of the longest central phase and the comparison's results.",
        used_for=["Solar eclipses lens: the check of every municipality's times"],
    )

    def fetch(self, force=False):
        for page in PAGES.values():
            self.download(f"{BASE}/{page}", page, force=force)

    def process(self):
        out = {eid: parse((self.raw_dir / page).read_text(encoding="utf-8"), eid) for eid, page in PAGES.items()}
        return {"eclipses": out, "citation": CITATION, "updated": UPDATED,
                "vintage": "IGN/OAN, Eclipses visibles en España (noviembre de 2025)", "_files": sorted(PAGES.values())}

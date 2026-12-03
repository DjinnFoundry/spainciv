"""The general election of July 2023 polling station by polling station («mesa»): the Ministerio del Interior's
results database (infoelectoral), «02202307_MESA.zip», summed to INE's census sections (pipeline/build/
spain_elecciones.py places them on the hexes with ine_secciones, DECISIONS E594).

The ZIP holds the files of the municipal one (infoelectoral) and two more, fixed width, latin-1, positions as in its
FICHEROS.doc:

* 09 polling stations: province (12-13), municipality (14-16, 999 = residents abroad, CERA), district (17-18),
  section (19-22: three digits and a space or a letter), station (23), census at the count (31-37), blank (66-72),
  null (73-79) and votes for lists (80-86), official data S/N (101).
* 10 votes per list per station: the same keys (1-23), list (24-29), votes (30-36).

A section's code is province + municipality + district + the section's three digits, INE's CUSEC. The CERA rows have
no section and are left out, as in the municipal file. Σ of file 10 must equal file 09's votes for lists in every
station, or the process fails; lists with no votes are dropped, as infoelectoral drops them.

The server answers scripts with a Cloudflare challenge, like infoelectoral's: the ZIP is saved with a browser and
checked against its pinned SHA-256 (core.fetch.adopt, DECISIONS F50).
"""

from __future__ import annotations

import urllib.error
import zipfile
from collections import Counter

from ...core import fetch
from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .infoelectoral import BASE, DOWNLOADS, LEGAL, NOTE, CloudflareError, missing_message, num, text

ID = "2023-07"
FILE = "02202307_MESA.zip"
URL = BASE + FILE
SHA256 = "e78fc231326a03cf67bbec87b7100ea0c8c46859daa1b2a631c06daaaf1717f8"
LAST_MODIFIED = "Wed, 27 Dec 2023 10:30:01 GMT"
CERA = "999"


def section_code(line: str) -> str | None:
    """INE's CUSEC of a station's row, or None for a CERA row."""
    if text(line, 14, 16) == CERA:
        return None
    sec = line[18:22]
    if not sec[:3].isdigit():
        raise ValueError(f"infoelectoral_mesas: section {sec!r}: {line[:30]!r}…")
    return text(line, 12, 13) + text(line, 14, 16) + text(line, 17, 18) + sec[:3]


def parse(f09: list[str], f10: list[str]) -> dict:
    """{sections: {CUSEC: {census, blank, null, votes {list: n}}}, stations, official}: the stations summed by
    section."""
    sections, lists, flags, stations = {}, Counter(), Counter(), 0
    for line in f09:
        code = section_code(line)
        if code is None:
            continue
        stations += 1
        s = sections.setdefault(code, {"census": 0, "blank": 0, "null": 0, "votes": Counter()})
        s["census"] += num(line, 31, 37)
        s["blank"] += num(line, 66, 72)
        s["null"] += num(line, 73, 79)
        lists[line[:23]] += num(line, 80, 86)
        flags[text(line, 101, 101)] += 1
    got = Counter()
    for line in f10:
        code = section_code(line)
        if code is None:
            continue
        if code not in sections:
            raise ValueError(f"infoelectoral_mesas: votes for section {code} without its row in file 09")
        n = num(line, 30, 36)
        got[line[:23]] += n
        if n:
            sections[code]["votes"][text(line, 24, 29)] += n
    off = [k for k in lists if got[k] != lists[k]]
    if off:
        raise ValueError(f"infoelectoral_mesas: in {len(off)} stations the lists' votes (file 10) do not add up to file "
                         f"09's ({off[0]!r}: {got[off[0]]} vs {lists[off[0]]})")
    if set(flags) - {"S"}:
        raise ValueError(f"infoelectoral_mesas: official-data flags {sorted(flags)}, expected all S")
    for s in sections.values():
        s["votes"] = dict(sorted(s["votes"].items()))
    return {"sections": dict(sorted(sections.items())), "stations": stations, "official": True}


def read_zip(path) -> dict:
    with zipfile.ZipFile(path) as zf:
        member = lambda kind: next(n for n in zf.namelist() if n.upper().startswith(kind + "02"))
        return parse(*(zf.read(member(k)).decode("latin-1").splitlines() for k in ("09", "10")))


class InfoelectoralMesas(Source):
    info = SourceInfo(
        id="infoelectoral_mesas",
        title="Congress of Deputies election of July 2023 by polling station, summed by census section",
        publisher="Ministerio del Interior, Subdirección General de Política Interior y Procesos Electorales "
        "(infoelectoral)",
        homepage=DOWNLOADS,
        license="General conditions for the reuse of public-sector information (Ley 37/2007; datos.gob.es legal "
        f"notice, referred to by infoelectoral's, {LEGAL}): reuse citing «Origen de los datos: Ministerio del "
        "Interior» and the date of the last update; the Ministry does not endorse this map",
        description="The official results of the general election of 23 July 2023 for each of its polling stations "
        "in Spain: census, blank and null votes and the votes for each list, filed under INE's census section. The "
        "residents abroad (CERA) have no section and are left out, as in the municipal file. «Origen de los datos: "
        "Ministerio del Interior».",
        used_for=["The lenses of the 2023 general election, section by section inside each municipality"],
    )

    def fetch(self, force: bool = False) -> None:
        dest = self.raw_dir / FILE
        if dest.exists() and not force:
            fetch.adopt(self.id, URL, FILE, sha256=SHA256, last_modified=LAST_MODIFIED, note=NOTE)
            return
        try:
            self.download(URL, FILE, force=force, expect_binary=True)
        except (urllib.error.HTTPError, fetch.UnexpectedContentError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
                if exc.code != 403:
                    raise
            raise CloudflareError(missing_message([(URL, dest)])) from None
        if (sha := read_manifest(self.id)[FILE]["sha256"]) != SHA256:
            raise ValueError(f"infoelectoral_mesas {FILE}: SHA-256 {sha} is not the pinned {SHA256}")

    def process(self) -> dict:
        entry = read_manifest(self.id).get(FILE)
        if not entry:
            raise FileNotFoundError(f"infoelectoral_mesas {FILE}: not fetched (run fetch infoelectoral_mesas)")
        if entry["sha256"] != SHA256:
            raise ValueError(f"infoelectoral_mesas {FILE}: the manifest's SHA-256 is not the pinned one")
        doc = read_zip(self.raw_dir / FILE)
        print(f"    {ID}: {doc['stations']:,} polling stations in {len(doc['sections']):,} sections")
        return {"vintage": f"Congreso {ID}; file of 27 December 2023", "id": ID, "file": FILE,
                "last_modified": LAST_MODIFIED, **doc, "_files": [FILE]}

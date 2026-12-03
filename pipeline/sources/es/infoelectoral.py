"""Congreso de los Diputados election results by municipality, every general election since 1977: the Ministerio del
Interior's results database (infoelectoral), one ZIP per election ("02YYYYMM_MUNI.zip").

Each ZIP holds fixed-width text files (ANSI / latin-1; FICHEROS.doc, the Ministry's format of 2010, says CR+LF, the
files end their lines in LF only; positions as in FICHEROS.doc),
read here by their two-digit type:

* 02 identification: the election date (columns 13-20, DDMMYYYY).
* 03 candidacies: code (9-14), siglas (15-64), name (65-214) and the candidacy it is accumulated with nationally
  (227-232, "cabecera de acumulación a nivel nacional": PSC and PSdeG count with PSOE).
* 05 municipal totals: province (12-13), municipality (14-16), district (17-18, 99 = the whole municipality), name
  (19-118), INE census (142-149), census at the count (150-157), blank (190-197), null (198-205), votes for lists
  (206-213), official data S/N (233). Only district 99 is read.
* 06 votes per list per municipality: province (10-11), municipality (12-14), district (15-16), list (17-22), votes
  (23-30).
* 07 / 08: the same above the municipality; the national row (community 99, province 99) includes the residents
  abroad (CERA), whose votes the Ministry does not split by municipality.

The municipal rows are residents in Spain (CER) only. Σ of file 06 should equal file 05's votes for lists in every
municipality: a difference beyond MISMATCH_MAX of the votes fails the process, a smaller one is reported (`mismatch`)
and the per-list votes are file 06's. Each municipality keeps its votes by the list that ran there (PSC in Barcelona); a
candidacy's `head` names the one it counts with nationally (PSOE), which file 08's national rows are summed by.

The server (infoelectoral.interior.gob.es) puts every scripted client behind a Cloudflare challenge (HTTP 403 "Just a
moment..."), so `fetch` cannot always download the ZIPs: it tries, and on a 403 stops naming each URL and the path to
save it at. A file saved there with a browser is checked against its pinned SHA-256 (`ELECTIONS`) and recorded with
core.fetch.adopt (DECISIONS F50). The Ministry revised several files in November 2025: a changed hash fails, and the new
file must be compared and its hash and Last-Modified updated here (and in CHANGELOG.md).
"""

from __future__ import annotations

import re
import urllib.error
from email.utils import parsedate_to_datetime
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ...core import fetch
from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo

BASE = "https://infoelectoral.interior.gob.es/estaticos/docxl/apliextr/"
DOWNLOADS = "https://infoelectoral.interior.gob.es/es/elecciones-celebradas/area-de-descargas/"
LEGAL = "https://infoelectoral.interior.gob.es/es/aviso-legal/"
NOTE = "descargado con navegador (reto de Cloudflare)"
CONGRESO = "02"
WHOLE = "99"  # district code of a municipality's total
NATIONAL = ("99", "99")  # community, province of the national row of files 07 and 08
# Files 05 and 06 must agree on every municipality's votes for lists; a few files disagree in some municipalities (2015:
# 2,237 of them, 0.17 % of the votes). Up to this share of the votes the difference is reported and file 06's per-list
# votes are used (DECISIONS E123); beyond it the process fails.
MISMATCH_MAX = 0.005


@dataclass(frozen=True)
class Pinned:
    ym: str  # YYYYMM of the election
    bytes: int
    last_modified: str  # the server's Last-Modified, the update date the licence asks to give
    sha256: str

    @property
    def id(self) -> str:
        return f"{self.ym[:4]}-{self.ym[4:]}"

    @property
    def file(self) -> str:
        return f"{CONGRESO}{self.ym}_MUNI.zip"

    @property
    def url(self) -> str:
        return BASE + self.file


# Downloaded through a browser on 28 November 2026 and checked (DECISIONS F50).
ELECTIONS = (
    Pinned("197706", 711356, "Tue, 16 Jul 2013 11:56:34 GMT", "6c199d2f43089f5bc68723eb7902e09061289478f44451f93c1e30a26cdc241f"),
    Pinned("197903", 796200, "Tue, 16 Jul 2013 11:56:36 GMT", "027104aa47098c46db8d7606679a6df931a7a977c61ecb80ef3dff64faba29b7"),
    Pinned("198210", 807453, "Mon, 12 Dec 2011 09:20:46 GMT", "238c6192e2f85ca1b4ca90fbdb0c391017360b0e638e0431d72510e70cab5a1f"),
    Pinned("198606", 813442, "Mon, 12 Dec 2011 09:20:47 GMT", "6533d3c04c18ec743893cf94fbe5cca73ae66a7c9834c086081fa49563a830c3"),
    Pinned("198910", 968436, "Mon, 12 Dec 2011 09:20:47 GMT", "4a9528a98f75a1213de2879e0581644951e858b06d1e7529e7728c51a99a3708"),
    Pinned("199306", 952528, "Mon, 12 Dec 2011 09:20:48 GMT", "a3669b6d66b47ffb2b9a2bed3c8882bb33cbb2a3f4cfacd423df72a913512d24"),
    Pinned("199603", 773371, "Mon, 12 Dec 2011 09:20:49 GMT", "a77ece57b36c322896b67a8489390f5f82a42314223dbea03fdadf36253c1251"),
    Pinned("200003", 851897, "Mon, 12 Dec 2011 09:20:50 GMT", "8cfe661bf09a5c8f5ff92001188458e8c519084b87a246f2bec16ebaafc8177c"),
    Pinned("200403", 911991, "Wed, 05 Nov 2025 13:48:41 GMT", "daa72b9bda2982b747d00b28a8cdceefcf228007bae592975bb108a685d944af"),
    Pinned("200803", 1077882, "Wed, 05 Nov 2025 13:46:44 GMT", "5baebc59c0d7a92b856b508d2308562b0df36429fae115e2e434e8090e39373c"),
    Pinned("201111", 743371, "Wed, 05 Nov 2025 13:48:41 GMT", "cee2816b2e5c5fafcbd3cbadedc6152c003d511c3e8824426beebe1b137ab46d"),
    Pinned("201512", 777708, "Wed, 05 Nov 2025 13:48:41 GMT", "8b927ad165b085fadacfd731a164d34e9bb69cd6a9a3da79632a745de059dacd"),
    Pinned("201606", 789566, "Fri, 19 Aug 2016 11:38:56 GMT", "c451a2ead4d648d6cf446831f6f703822248fba4e46cdc3dd4e410e68233d567"),
    Pinned("201904", 739382, "Thu, 06 Nov 2025 12:27:33 GMT", "9f25fd6673ca35bf2fdb84a6a19428750185e6d0b46d60e20f0e48a2a13a1e88"),
    Pinned("201911", 863207, "Thu, 26 Dec 2019 16:10:59 GMT", "1be96a39f89be8545470b423bb1c24afb399520e6ba632890c04373c2da971d3"),
    Pinned("202307", 856306, "Wed, 27 Dec 2023 10:30:01 GMT", "08cc98de85fa91f3e808705b9cb1886f63a78997b3563a106f5bedb213aee420"),
)

MEMBER = re.compile(r"(?:^|/)(\d\d)(\d\d)(\d{4})\.DAT$", re.I)


class CloudflareError(RuntimeError):
    """The server answered a script with its browser challenge: the files must be saved with a browser."""


def num(line: str, start: int, end: int) -> int:
    """The number at 1-based columns start..end; anything but digits fails (the build must not guess)."""
    field = line[start - 1:end]
    if not field.isdigit():
        raise ValueError(f"infoelectoral: {field!r} at columns {start}-{end} is not a number: {line[:40]!r}…")
    return int(field)


def text(line: str, start: int, end: int) -> str:
    return line[start - 1:end].strip()


def members(zf: zipfile.ZipFile, kind: str = CONGRESO) -> dict[str, list[str]]:
    """The ZIP's data files by their two-digit type ("02", "03", …), decoded from latin-1, one line per record."""
    out = {}
    for name in zf.namelist():
        m = MEMBER.search(name)
        if m and m.group(2) == kind:
            out[m.group(1)] = zf.read(name).decode("latin-1").splitlines()
    return out


def heads(candidacies: dict[str, dict]) -> dict[str, str]:
    """Each candidacy code → the code its votes count with nationally: its national head when that is a candidacy of
    the file (followed to the end of the chain), else itself."""
    def head(code: str, seen: tuple = ()) -> str:
        h = candidacies[code]["head_raw"]
        if h == code or h not in candidacies or code in seen:
            return code
        return head(h, seen + (code,))
    return {code: head(code) for code in candidacies}


def parse(files: dict[str, list[str]], pinned: Pinned | None = None) -> dict:
    """One election from its files (`members`): {id, date, official, candidacies {code: {siglas, name, head}},
    municipalities {ine5: {name, census_ine, census, voters, blank, null, votes {candidacy: n}}}, mismatch {municipalities,
    votes} (file 06 against file 05), national {census_ine,
    census, voters, blank, null, lists, valid, lists_08 (Σ file 08)}, national_top [[head, votes], …] (file 08, most
    votes first)}."""
    for kind in ("02", "03", "05", "06", "07", "08"):
        if kind not in files:
            raise ValueError(f"infoelectoral {pinned.file if pinned else ''}: no file of type {kind}")
    ident = files["02"][0]
    day, month, year = num(ident, 13, 14), num(ident, 15, 16), num(ident, 17, 20)
    date = f"{year:04d}-{month:02d}-{day:02d}"
    if pinned and date[:7] != pinned.id:
        raise ValueError(f"infoelectoral {pinned.file}: file 02 dates the election {date}")

    raw = {}
    for line in files["03"]:
        code = text(line, 9, 14)
        raw[code] = {"siglas": text(line, 15, 64), "name": text(line, 65, 214), "head_raw": text(line, 227, 232)}
    head_of = heads(raw)
    candidacies = {code: {"siglas": c["siglas"], "name": c["name"], "head": head_of[code]} for code, c in raw.items()}

    municipalities, flags = {}, Counter()
    for line in files["05"]:
        if text(line, 17, 18) != WHOLE:
            continue
        code = text(line, 12, 13) + text(line, 14, 16)
        if code[2:] == "999":
            raise ValueError(f"infoelectoral: a municipal row with code {code} (residents abroad?) in file 05")
        if code in municipalities:
            raise ValueError(f"infoelectoral: two municipal rows for {code}")
        blank, null, lists = num(line, 190, 197), num(line, 198, 205), num(line, 206, 213)
        municipalities[code] = {"name": text(line, 19, 118), "census_ine": num(line, 142, 149),
                                "census": num(line, 150, 157), "voters": blank + null + lists, "blank": blank,
                                "null": null, "lists": lists, "votes": Counter()}
        flags[text(line, 233, 233)] += 1
    for line in files["06"]:
        if text(line, 15, 16) != WHOLE:
            continue
        code, cand = text(line, 10, 11) + text(line, 12, 14), text(line, 17, 22)
        if code not in municipalities:
            raise ValueError(f"infoelectoral: votes for {code} in file 06 without its row in file 05")
        if cand not in candidacies:
            raise ValueError(f"infoelectoral: votes for list {cand} in {code}, not a candidacy of file 03")
        municipalities[code]["votes"][cand] += num(line, 23, 30)
    off = [c for c, m in municipalities.items() if sum(m["votes"].values()) != m["lists"]]
    gap = sum(abs(sum(municipalities[c]["votes"].values()) - municipalities[c]["lists"]) for c in off)
    lists_05 = sum(m["lists"] for m in municipalities.values())
    if gap > MISMATCH_MAX * lists_05:
        c = off[0]
        raise ValueError(f"infoelectoral: in {len(off)} municipalities the lists' votes (file 06) do not add up to "
                         f"file 05's, {gap:,} votes in all ({c}: {sum(municipalities[c]['votes'].values())} vs "
                         f"{municipalities[c]['lists']})")
    if off:
        print(f"    NOTE: {date[:7]}: in {len(off)} municipalities the lists' votes (file 06) differ from file 05's, "
              f"{gap:,} votes in all ({gap / lists_05:.2%}); the lists' votes are file 06's")
    for m in municipalities.values():
        del m["lists"]
        m["votes"] = {h: n for h, n in sorted(m["votes"].items(), key=lambda kv: (-kv[1], kv[0])) if n}

    nat_rows = [line for line in files["07"] if (text(line, 10, 11), text(line, 12, 13)) == NATIONAL]
    if len(nat_rows) != 1:
        raise ValueError(f"infoelectoral: {len(nat_rows)} national rows in file 07")
    n = nat_rows[0]
    blank, null, lists = num(n, 126, 133), num(n, 134, 141), num(n, 142, 149)
    national = {"census_ine": num(n, 78, 85), "census": num(n, 86, 93), "voters": blank + null + lists,
                "blank": blank, "null": null, "lists": lists, "valid": lists + blank}
    top = Counter()
    for line in files["08"]:
        if (text(line, 10, 11), text(line, 12, 13)) == NATIONAL:
            top[head_of[text(line, 15, 20)]] += num(line, 21, 28)
    # File 08's national rows and file 07's votes for lists disagree by a few votes in some files (16 in 2000): both
    # are kept, and the difference is reported (`lists_08`), never smoothed over.
    national["lists_08"] = sum(top.values())
    if national["lists_08"] != lists:
        print(f"    NOTE: {date[:7]}: the national lists' votes of file 08 add up to {national['lists_08']:,}, file 07 "
              f"says {lists:,}")
    official = set(flags) | {text(n, 172, 172)}
    if not official <= {"S", "N"} or len(official) != 1:
        raise ValueError(f"infoelectoral: official-data flags {sorted(official)}, expected all S or all N")
    return {"id": date[:7], "date": date, "official": official == {"S"}, "candidacies": candidacies,
            "municipalities": municipalities, "national": national,
            "mismatch": {"municipalities": len(off), "votes": gap},
            "national_top": sorted(([h, v] for h, v in top.items() if v), key=lambda hv: (-hv[1], hv[0]))}


def read_zip(path: Path, pinned: Pinned | None = None) -> dict:
    with zipfile.ZipFile(path) as zf:
        return parse(members(zf), pinned)


def missing_message(rows: list[tuple[str, Path]]) -> str:
    lines = "\n".join(f"  {url}\n    → {dest}" for url, dest in rows)
    return (f"infoelectoral.interior.gob.es answers scripts with a Cloudflare challenge (HTTP 403). Download these "
            f"files with a browser and save them at the paths shown, then run fetch again (each is checked against its "
            f"pinned SHA-256):\n{lines}")


class Infoelectoral(Source):
    info = SourceInfo(
        id="infoelectoral",
        title="Congress of Deputies election results by municipality, 1977-2023 (16 general elections)",
        publisher="Ministerio del Interior, Subdirección General de Política Interior y Procesos Electorales "
        "(infoelectoral)",
        homepage=DOWNLOADS,
        license="General conditions for the reuse of public-sector information (Ley 37/2007; datos.gob.es legal "
        "notice, referred to by infoelectoral's): reuse citing «Origen de los datos: Ministerio del Interior» and the "
        "date of the last update, without distorting the meaning; the Ministry does not endorse this map",
        description="The Ministry's results database: for each general election, one row per municipality with its "
        "census, voters, blank and null votes and the votes for each list, and the national totals, which also count "
        "the residents abroad (CERA), whose votes it does not split by municipality. The files until 1996 are flagged "
        "as not official (scrutiny data of the Ministry); from 2000 on, official. infoelectoral.interior.gob.es puts "
        "scripted clients behind a Cloudflare challenge, so the ZIPs were downloaded with a browser and are checked "
        "against their pinned SHA-256. «Origen de los datos: Ministerio del Interior».",
        used_for=["Lenses of the most voted list, turnout, vote fragmentation and vote by list, one general election at "
                  "a time",
                  "Turnout clue of the daily game"],
    )

    def fetch(self, force: bool = False) -> None:
        missing = []
        for e in ELECTIONS:
            dest = self.raw_dir / e.file
            if dest.exists() and not force:
                fetch.adopt(self.id, e.url, e.file, sha256=e.sha256, last_modified=e.last_modified, note=NOTE)
                continue
            try:
                self.download(e.url, e.file, force=force, expect_binary=True)
            except urllib.error.HTTPError as exc:
                exc.close()
                if exc.code != 403:
                    raise
                missing.append((e.url, dest))
                continue
            except fetch.UnexpectedContentError:
                missing.append((e.url, dest))
                continue
            sha = read_manifest(self.id)[e.file]["sha256"]
            if sha != e.sha256:
                raise ValueError(f"infoelectoral {e.file}: downloaded SHA-256 {sha} is not the pinned {e.sha256}; the "
                                 f"Ministry may have revised the file: compare it, then update ELECTIONS")
        if missing:
            raise CloudflareError(missing_message(missing))

    def process(self) -> dict:
        manifest = read_manifest(self.id)
        elections = []
        for e in ELECTIONS:
            entry = manifest.get(e.file)
            if not entry:
                raise FileNotFoundError(f"infoelectoral {e.file}: not fetched (run fetch infoelectoral)")
            if entry["sha256"] != e.sha256:
                raise ValueError(f"infoelectoral {e.file}: the manifest's SHA-256 is not the pinned one")
            doc = read_zip(self.raw_dir / e.file, e)
            doc |= {"file": e.file, "last_modified": e.last_modified}
            elections.append(doc)
            print(f"    {e.id}: {len(doc['municipalities'])} municipalities, "
                  f"{'official' if doc['official'] else 'not official'}, national census {doc['national']['census']:,}")
        last = ELECTIONS[-1]
        updated = max(parsedate_to_datetime(e.last_modified) for e in ELECTIONS)
        return {"vintage": f"Congreso {ELECTIONS[0].ym[:4]}-{last.ym[:4]}; files of "
                           f"{updated.day} {updated:%B %Y}",
                "_files": [e.file for e in ELECTIONS], "elections": elections}

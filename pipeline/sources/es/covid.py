"""COVID-19 notified to the Red Nacional de Vigilancia Epidemiológica (RENAVE), by province of residence and day: the
definitive files of the Centro Nacional de Epidemiología (ISCIII), consolidated on 5 July 2023 and extracted on
3 November 2023, so they will not change.

* `casos_hosp_uci_def_sexo_edad_provres.csv`: cases, hospital admissions, ICU admissions and deaths of all ages, by
  province, sex, age group and day, 1 January 2020 to 27 March 2022.
* `hosp_uci_def_sexo_edad_provres_todas_edades.csv`: admissions, ICU admissions and deaths of all ages from 28 March 2022
  to 5 July 2023. From 28 March 2022 only cases aged 60 and over are notified, so this file has no cases.
* `metadata_casos_hosp_uci_def_sexo_edad_provres.pdf`: what each column means and which date dates each record.

The ISCIII host answers 503 ("Aplicación en mantenimiento") since at least 28 November 2026. `fetch` tries it first and
then the Internet Archive copy pinned in FILES; either way the file must have the pinned SHA256, or the fetch fails and
asks for a re-check (the censos_fauna precedent). The manifest records the URL that served each file.

Cleaning (DECISIONS E182): the header must be the expected one exactly (a 200 HTML page fails here), every number must
read `^\\d+$`, every code must be a province (ISO 3166-2:ES, provinces.py) or NC, every sex and age group one of the
metadata's, every date an ISO date. The first file must end on 27 March 2022 and the second start on 28 March 2022. Sex and
age are summed away. Weeks run Monday to Sunday, keyed by the Monday; the complete weeks are kept and the days of the
incomplete first and last weeks are dropped and counted. NC (no province) goes to `unknown`: it counts for Spain and for
no province, as the ISCIII counts the nation.
"""

from __future__ import annotations

import csv
import hashlib
import re
import urllib.error
from dataclasses import dataclass
from datetime import date, timedelta

from ...core.fetch import UnexpectedContentError
from ...core.source import Source, SourceInfo
from .provinces import PROVINCES

LIVE = "https://cnecovid.isciii.es/covid19/"  # 503 since at least 28 November 2026
HOMEPAGE = "https://web.archive.org/web/20250102182947/" + LIVE  # the copy the panel links too
BASE = LIVE + "resources/"
ARCHIVE = "https://web.archive.org/web/{stamp}id_/" + BASE
CONSOLIDATED = "2023-07-05"  # "consolidada a 5 de julio de 2023" (Documentación y datos)
EXTRACTED = "2023-11-03"  # "habiéndose hecho la extracción de datos el 3 de noviembre de 2023"
SPLIT = date(2022, 3, 28)  # first day of the second file; from then on only cases aged 60 and over are notified
NUMBER = re.compile(r"^\d+$")
ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEXES = frozenset({"H", "M", "NC"})
AGES = frozenset({"0-9", "10-19", "20-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80+", "NC"})
UNKNOWN = "NC"
MEASURES = ("cases", "hosp", "icu", "deaths")  # icu is counted in the totals and not shown (DECISIONS E183)
COLUMNS = {"num_casos": "cases", "num_hosp": "hosp", "num_uci": "icu", "num_def": "deaths"}
INE_OF_ISO = {iso: ine for ine, (iso, _) in PROVINCES.items()}
ARCHIVE_TRIES = 3  # the Internet Archive once answered 0 bytes and the next request worked
NETWORK = (urllib.error.URLError, ConnectionError, TimeoutError)  # an HTTPError (5xx) is a URLError


@dataclass(frozen=True)
class File:
    name: str
    sha256: str
    bytes: int
    stamp: str  # the Wayback snapshot holding these exact bytes
    header: tuple[str, ...] = ()

    @property
    def url(self) -> str:
        return BASE + self.name

    @property
    def archive(self) -> str:
        return ARCHIVE.format(stamp=self.stamp) + self.name


ALL_AGES = File("casos_hosp_uci_def_sexo_edad_provres.csv",
                "f674793e2c23ae6be71b49b42ad42075eea17e7f35cea0b0ab66881810e80da6", 38_401_975, "20240418071534",
                ("provincia_iso", "sexo", "grupo_edad", "fecha", "num_casos", "num_hosp", "num_uci", "num_def"))
AFTER = File("hosp_uci_def_sexo_edad_provres_todas_edades.csv",
             "97674dbcb546b8aae70b02111ff948bc230b5512c386203ca6fb0ab1c410a0b7", 20_250_752, "20250102184213",
             ("provincia_iso", "sexo", "grupo_edad", "fecha", "num_hosp", "num_uci", "num_def"))
METADATA = File("metadata_casos_hosp_uci_def_sexo_edad_provres.pdf",
                "d4113b1c1da13b20aca2d6237f25db3c9e16f6a60d3d2b5c34288991467f0c18", 183_802, "20220729220228")
FILES = (ALL_AGES, AFTER, METADATA)


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def daily(lines, file: File) -> tuple[dict, date, date]:
    """Sum one CSV (an iterable of text lines) over sex and age: {(INE code or NC, day): {measure: n}}, with its first
    and last day. Raises ValueError on anything the cleaning rules (module docstring) reject."""
    rows = csv.reader(lines)
    header = tuple(next(rows, ()))
    if header != file.header:
        raise ValueError(f"{file.name}: header {header[:8]!r} is not {file.header!r}")
    measures = [COLUMNS[c] for c in file.header[4:]]
    out: dict[tuple[str, date], dict[str, int]] = {}
    first = last = None
    for n, row in enumerate(rows, start=2):
        if len(row) != len(header):
            raise ValueError(f"{file.name} line {n}: {len(row)} fields, expected {len(header)}")
        iso, sex, age, day, *nums = row
        where = UNKNOWN if iso == UNKNOWN else INE_OF_ISO.get(iso)
        if where is None:
            raise ValueError(f"{file.name} line {n}: {iso!r} is not a province code")
        if sex not in SEXES or age not in AGES:
            raise ValueError(f"{file.name} line {n}: sex {sex!r} or age group {age!r} not in the metadata")
        try:
            d = date.fromisoformat(day) if ISO_DAY.match(day) else None
        except ValueError:
            d = None
        if d is None:
            raise ValueError(f"{file.name} line {n}: {day!r} is not an ISO date")
        bad = [v for v in nums if not NUMBER.match(v)]
        if bad:
            raise ValueError(f"{file.name} line {n}: {bad[0]!r} is not a count")
        acc = out.setdefault((where, d), dict.fromkeys(measures, 0))
        for m, v in zip(measures, nums):
            acc[m] += int(v)
        first = d if first is None or d < first else first
        last = d if last is None or d > last else last
    if first is None:
        raise ValueError(f"{file.name}: no rows")
    return out, first, last


def complete_weeks(first: date, last: date) -> list[date]:
    """The Mondays of the Monday-to-Sunday weeks that lie wholly between `first` and `last`."""
    monday = first + timedelta(days=(7 - first.weekday()) % 7)
    out = []
    while monday + timedelta(days=6) <= last:
        out.append(monday)
        monday += timedelta(days=7)
    return out


def weekly(days: dict, weeks: list[date], cases_last: date) -> dict:
    """The weekly series of both files' days ({(code, day): {measure: n}}) on `weeks` (Mondays): per INE code and for
    NC, `cases`, `hosp` and `deaths` as one integer a week, `cases` null from the first week that ends after
    `cases_last`. Days outside the weeks are dropped and counted ({before, after}: per measure; `days`: their range)."""
    at = {w: k for k, w in enumerate(weeks)}
    start, end = weeks[0], weeks[-1] + timedelta(days=6)
    cases_until = max(k for k, w in enumerate(weeks) if w + timedelta(days=6) <= cases_last)

    def blank() -> dict:
        return {"cases": [0] * (cases_until + 1) + [None] * (len(weeks) - cases_until - 1),
                "hosp": [0] * len(weeks), "deaths": [0] * len(weeks)}

    provinces = {code: blank() for code in sorted(PROVINCES)}
    unknown = blank()
    dropped = {side: {"days": None, **dict.fromkeys(MEASURES, 0)} for side in ("before", "after")}
    for (code, d), v in days.items():
        if d < start or d > end:
            side = dropped["before" if d < start else "after"]
            for m in MEASURES:
                side[m] += v.get(m, 0)
            lo, hi = side["days"] or (d, d)
            side["days"] = (min(lo, d), max(hi, d))
            continue
        k = at[d - timedelta(days=d.weekday())]
        s = unknown if code == UNKNOWN else provinces[code]
        for m in ("hosp", "deaths"):
            s[m][k] += v.get(m, 0)
        if "cases" in v:
            if k > cases_until:
                raise ValueError(f"cases on {d}, after the last week with all-ages cases ({weeks[cases_until]})")
            s["cases"][k] += v["cases"]
    for side in dropped.values():
        side["days"] = [x.isoformat() for x in side["days"]] if side["days"] else None
    return {"weeks": [w.isoformat() for w in weeks], "cases_until": cases_until, "provinces": provinces,
            "unknown": unknown, "dropped": dropped}


def totals(days: dict) -> dict:
    """Σ of each measure by province and for NC: {provinces: {m: n}, unknown: {m: n}}."""
    out = {"provinces": dict.fromkeys(MEASURES, 0), "unknown": dict.fromkeys(MEASURES, 0)}
    for (code, _), v in days.items():
        side = out["unknown" if code == UNKNOWN else "provinces"]
        for m, n in v.items():
            side[m] += n
    return out


class IsciiiCovid(Source):
    info = SourceInfo(
        id="isciii_covid",
        title="COVID-19 cases, hospital admissions and deaths notified to RENAVE, by province of residence and day "
        "(definitive files, consolidated 5 July 2023)",
        publisher="Centro Nacional de Epidemiología (ISCIII), Red Nacional de Vigilancia Epidemiológica (RENAVE); "
        "listed on datos.gob.es by the Ministerio de Sanidad",
        homepage=HOMEPAGE,
        license="Reuse basis under review (DECISIONS F70): the files are not listed on datos.gob.es themselves; the "
        "dataset there lists the ISCIII COVID-19 page that publishes them, and the datos.gob.es and Ministry of Health "
        "legal notices allow reuse citing the source and its date without distorting the data (Ley 37/2007, RD "
        "1495/2011). The isciii.es legal notice forbids reproducing its web content without the ISCIII's express "
        "authorisation, which conflicts with that. Cited as \"RENAVE, Centro Nacional de Epidemiología (ISCIII)\", "
        "consolidated 5 July 2023; neither the Ministry nor the ISCIII endorses this map",
        description="The individual COVID-19 notifications made to RENAVE through SiViEs, following the surveillance "
        "strategy in force at each moment, summed by province of residence, sex, age group and day. The ISCIII calls "
        "these files the definitive information of the pandemic notified to RENAVE, consolidated on 5 July 2023 and "
        "extracted on 3 November 2023. A case is dated by its diagnosis, an admission by its admission date and a death "
        "by its date of death, each with the fallbacks the metadata file lists. From 28 March 2022 only cases aged 60 "
        "and over are notified; admissions and deaths go on for every age until 5 July 2023. The ISCIII host is down "
        "for maintenance, so the files come from the Internet Archive copies with the same SHA256.",
        used_for=["COVID-19 lenses: reported cases, hospital admissions and reported deaths per 100,000 by province, "
                  "week by week"],
    )

    def _fetch_file(self, f: File, force: bool) -> None:
        path = self.raw_dir / f.name
        if path.exists() and not force and sha256(path) == f.sha256:
            return
        try:
            self.download(f.url, f.name, force=True, expect_binary=True)
            if sha256(path) == f.sha256:
                return
            print(f"      {f.name} from the ISCIII has SHA256 {sha256(path)}, not the pinned one: trying the archive")
        except (*NETWORK, UnexpectedContentError) as exc:
            print(f"      the ISCIII did not serve {f.name} ({exc}): trying the archive")
        self.discard(f.name)
        for _ in range(ARCHIVE_TRIES):
            try:
                self.download(f.archive, f.name, force=True, expect_binary=True)
            except NETWORK as exc:
                print(f"      the archive did not serve {f.name} ({exc}): trying again")
                continue
            if (got := sha256(path)) == f.sha256:
                return
            self.discard(f.name)
            print(f"      the archive copy of {f.name} has SHA256 {got}, not the pinned one")
        raise RuntimeError(f"{f.name}: neither the ISCIII nor the archive served the pinned file (SHA256 {f.sha256}): "
                           "re-check the source and update FILES")

    def fetch(self, force=False):
        for f in FILES:
            self._fetch_file(f, force)

    def process(self):
        for f in FILES:
            if (got := sha256(self.raw_dir / f.name)) != f.sha256:
                raise RuntimeError(f"{f.name} has changed (SHA256 {got}, pinned {f.sha256}): re-check it and update FILES")
        days: dict = {}
        ends = {}
        file_totals = {}
        for f in (ALL_AGES, AFTER):
            with open(self.raw_dir / f.name, encoding="utf-8", newline="") as lines:
                d, first, last = daily(lines, f)
            ends[f.name] = (first, last)
            file_totals[f.name] = totals(d)
            days.update(d)
        (first, last_all), (first_after, last) = ends[ALL_AGES.name], ends[AFTER.name]
        if last_all != SPLIT - timedelta(days=1) or first_after != SPLIT:
            raise ValueError(f"{ALL_AGES.name} ends on {last_all} and {AFTER.name} starts on {first_after}: expected "
                             f"{SPLIT - timedelta(days=1)} and {SPLIT}, with no gap and no overlap")
        out = weekly(days, complete_weeks(first, last), last_all)
        w = out["weeks"]
        print(f"    {len(w)} weeks {w[0]}…{w[-1]}; all-ages cases to the week of {w[out['cases_until']]}")
        for name, t in file_totals.items():
            print(f"    {name}: " + ", ".join(f"{m} {t['provinces'][m]} + {t['unknown'][m]} NC" for m in MEASURES))
        for side, v in out["dropped"].items():
            print(f"    dropped {side} the complete weeks ({v['days']}): " + ", ".join(f"{m} {v[m]}" for m in MEASURES))
        return {"vintage": "RENAVE (ISCIII), consolidated 5 July 2023",
                "_files": [f.name for f in FILES], **out, "totals": file_totals,
                "consolidated": CONSOLIDATED, "extracted": EXTRACTED}

"""Life satisfaction and trust in others by autonomous community: INE's Encuesta de Condiciones de Vida (ECV).

The ECV asks every resident aged 16 and over of some 29,000 households two questions on a 0 to 10 scale: "¿Cuál es su
grado de satisfacción global con su vida en la actualidad?" (variable PW010) and how much they trust most people
(PW191). INE draws an independent sample for each autonomous community ("En cada Comunidad Autónoma se diseña una
muestra independiente que la representa", ECV methodology, section 8.1), so the community is the finest level the
survey speaks for. Two inputs per measure:

* INE's published share of 7 to 10 ("alta o muy alta") by community, tables 74726 (life) and 74606 (trust), every year
  since 2021 (and 2013, 2018): the figure the map shows.
* The public microdata of YEAR (datos_<YEAR>.zip: the household register ECV_Td with DB040, the NUTS 2 region, and the
  personal file ECV_Tp with PB040, the cross-sectional weight of every person aged 16 and over, and the two scores with
  their flags). From them, our own estimate of each share, its sample (people and households) and a standard error,
  `estimate()`: a linearised ratio with households as clusters. The public file has no strata or primary sampling
  units (no DB050, DB060), so this leaves out the clustering of the census sections and the error it gives is a lower
  bound. `process` fails if a community's own estimate is more than TOLERANCE from INE's table, which checks both
  the method and the NUTS 2 → community table (NUTS2).
"""

from __future__ import annotations

import csv
import io
import math
import zipfile
from collections import defaultdict

from ...core.source import Source, SourceInfo
from .ine import CSV, LICENSE, number, read_rows, split_geo
from .provinces import COMMUNITIES

YEAR = 2025
SERIES_FROM = 2021  # the yearly series the tooltip prints (the survey asked it in 2013 and 2018, then every year)
CUT = 7  # "alta o muy alta": 7 to 10 out of 10 (the tables' note)
Z = 1.96  # a 95 % margin is Z standard errors
TOLERANCE = 0.001  # 0.1 points: INE publishes one decimal (71.65 shows as 71.6)
MICRODATA = "https://www.ine.es/ftp/microdatos/ecv/ecv_b2013/datos_{year}.zip"
# measure → (INE table, ECV variable)
TABLES = {"life_satisfaction": (74726, "PW010"), "social_trust": (74606, "PW191")}
# DB040 (NUTS 2 region) → INE community code (provinces.COMMUNITIES).
NUTS2 = {
    "ES11": "12", "ES12": "03", "ES13": "06", "ES21": "16", "ES22": "15", "ES23": "17", "ES24": "02", "ES30": "13",
    "ES41": "07", "ES42": "08", "ES43": "11", "ES51": "09", "ES52": "10", "ES53": "04", "ES61": "01", "ES62": "14",
    "ES63": "18", "ES64": "19", "ES70": "05",
}
NATION = "nation"


def estimate(people) -> dict:
    """The weighted share of people with y = 1 and its standard error, from (household, weight, y) triples.

    share p = Σ w·y / Σ w. Each household h adds z_h = Σ_{i∈h} w_i·(y_i − p); with m households,
    V = m / (m − 1) · Σ z_h² / (Σ w)² (the with-replacement ultimate-cluster variance of a ratio, households as
    clusters), se = √V. Also n (people) and households."""
    by_household: dict[str, list[tuple[float, int]]] = defaultdict(list)
    for household, w, y in people:
        by_household[household].append((w, y))
    m = len(by_household)
    if m < 2:
        raise ValueError(f"an estimate needs two households or more, got {m}")
    total = sum(w for rows in by_household.values() for w, _ in rows)
    p = sum(w * y for rows in by_household.values() for w, y in rows) / total
    z2 = sum(sum(w * (y - p) for w, y in rows) ** 2 for rows in by_household.values())
    return {"share": p, "se": math.sqrt(m / (m - 1) * z2 / total ** 2),
            "n": sum(len(rows) for rows in by_household.values()), "households": m}


def scored(score: str, flag: str) -> int | None:
    """1 if a score is CUT or more, 0 below, None if the person did not answer (a flag other than 1: −1 missing,
    −2 not applicable, −3 not selected)."""
    if flag.strip() != "1" or not score.strip():
        return None
    return int(int(score) >= CUT)


def table_series(rows: list[list[str]], table: int) -> dict[str, dict[str, float]]:
    """code (or NATION) → year → share (0..1) of an INE table "Comunidad autónoma;Periodo;Total". A community's
    name must be the one provinces.COMMUNITIES gives its code."""
    out: dict[str, dict[str, float]] = {}
    for geo, year, value in (r[:3] for r in rows if len(r) >= 3):
        code, name = split_geo(geo)
        if code is None:
            if name != "Total Nacional":
                raise RuntimeError(f"table {table}: unexpected row {geo!r}")
            code = NATION
        elif COMMUNITIES.get(code, (None,))[0] != name:
            raise RuntimeError(f"table {table}: community {geo!r} is not {COMMUNITIES.get(code, ('unknown',))[0]!r}")
        v = number(value)
        if v is not None:
            out.setdefault(code, {})[year.strip()] = round(v / 100, 4)
    return out


def inner_csv(outer: zipfile.ZipFile, name: str, member: str) -> io.TextIOWrapper:
    """A CSV of one of the outer zip's inner zips, read as text."""
    inner = zipfile.ZipFile(io.BytesIO(outer.read(name)))
    return io.TextIOWrapper(io.BytesIO(inner.read(member)), encoding="utf-8-sig", newline="")


class IneEcvBienestar(Source):
    info = SourceInfo(
        id="ine_ecv_bienestar",
        title="Life satisfaction and trust in others by autonomous community (Encuesta de Condiciones de Vida, tables "
        "74726 and 74606, and the ECV microdata)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=74726",
        license=LICENSE,
        description="The share of residents aged 16 and over who rate their life satisfaction (ECV variable PW010) and "
        "their trust in most people (PW191) 7 to 10 out of 10, by autonomous community, from INE's tables 74726 and "
        "74606, the yearly series since 2021. The ECV's public microdata of the same year give each community's "
        "sample (people, households) and a standard error worked out here, with households as clusters (the file has "
        "no strata or census sections, so it is a lower bound); the shares they give must match the tables to 0.1 "
        "points.",
        used_for=["Life satisfaction lens", "Trust in others lens", "Unciv: the wellbeing trait"],
    )

    def _table_file(self, table: int) -> str:
        return f"{table}.csv"

    def _zip_file(self) -> str:
        return f"datos_{YEAR}.zip"

    def fetch(self, force=False):
        for table, _ in TABLES.values():
            self.download(CSV.format(table=table), self._table_file(table), force=force)
        self.download(MICRODATA.format(year=YEAR), self._zip_file(), force=force, expect_binary=True)

    def microdata(self) -> tuple[dict[str, str], list[dict[str, str]]]:
        """(household → community code, the personal rows) of the YEAR microdata."""
        yy = f"{YEAR % 100:02d}"
        with zipfile.ZipFile(self.raw_dir / self._zip_file()) as outer:
            community = {}
            for r in csv.DictReader(inner_csv(outer, f"ECV_Td_{YEAR}.zip", f"CSV/esudb{yy}d.csv")):
                region = r["DB040"].strip()
                if region not in NUTS2:
                    raise RuntimeError(f"{self.id}: household {r['DB030']} in unknown region {region!r}")
                community[r["DB030"].strip()] = NUTS2[region]
            keep = ["PB030", "PB040", *(f"{v}{s}" for _, v in TABLES.values() for s in ("", "_F"))]
            people = [{k: r[k] for k in keep}
                      for r in csv.DictReader(inner_csv(outer, f"ECV_Tp_{YEAR}.zip", f"CSV/esudb{yy}p.csv"))]
        return community, people

    def process(self):
        community, people = self.microdata()
        measures, latest = {}, YEAR
        for key, (table, var) in TABLES.items():
            series = table_series(read_rows(self.raw_dir / self._table_file(table)), table)
            years = {int(y) for s in series.values() for y in s}
            latest = max(latest, max(years))
            missing = sorted(c for c in [NATION, *COMMUNITIES] if str(YEAR) not in series.get(c, {}))
            if missing:
                raise RuntimeError(f"{self.id}: table {table} has no {YEAR} figure for {missing}")
            triples: dict[str, list] = defaultdict(list)
            for r in people:
                y = scored(r[var], r[f"{var}_F"])
                if y is None:
                    continue
                household = r["PB030"].strip()[:-2]
                t = (household, float(r["PB040"]), y)
                triples[community[household]].append(t)
                triples[NATION].append(t)
            out = {}
            for code in [NATION, *COMMUNITIES]:
                e = estimate(triples[code])
                published = series[code][str(YEAR)]
                if abs(e["share"] - published) > TOLERANCE:
                    raise RuntimeError(f"{self.id}: {var} in {code}: the microdata give {e['share']:.4f}, table {table} "
                                       f"{published}")
                out[code] = {"share": published, "micro_share": round(e["share"], 5), "n": e["n"],
                             "households": e["households"], "se": round(e["se"], 5),
                             "margin": round(Z * e["se"], 5),
                             "series": {y: v for y, v in sorted(series[code].items()) if int(y) >= SERIES_FROM}}
            nation = out.pop(NATION)
            nation.pop("margin")
            measures[key] = {"variable": var, "table": table, "nation": nation, "communities": out}
        return {
            "vintage": f"INE Encuesta de Condiciones de Vida {YEAR}",
            "_files": [*(self._table_file(t) for t, _ in TABLES.values()), self._zip_file()],
            "year": YEAR, "latest_published": latest, "measures": measures,
        }

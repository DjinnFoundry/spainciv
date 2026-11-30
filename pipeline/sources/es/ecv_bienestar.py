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
  `estimate()`: a linearised ratio with households as clusters. `process` fails if a community's own estimate is more
  than TOLERANCE from INE's table, which checks both the method and the NUTS 2 → community table (NUTS2).
* The design effect. The public file has no strata or primary sampling units (no DB050, DB060), so the household
  error leaves out the clustering of the census sections and is too small. INE reports to Eurostat the standard
  errors of the survey's income variables worked out with the full design (strata DB050, sections DB060: the Spanish
  quality report of EU-SILC, Annex 3, CALIBRATION). `design_effect()` works out the same means and our household
  errors from the microdata of the annex's year and takes the larger squared ratio, INE's error over ours, of the
  national figures of CALIBRATION_VARIABLES; every standard error is multiplied by its square root. Our means must
  equal the annex's to CALIBRATION_TOLERANCE, or `process` fails. The regional columns of the annex are not used:
  their means differ from the public file's by up to 6 % (the annex's regional weights are not the public ones), so
  their ratios would compare different estimates.
* For each community, the same estimate for the rest of Spain (`rest`), against which `spain_wellbeing.compare`
  tests it: the community and the rest are independent samples, while Spain contains the community.
"""

from __future__ import annotations

import csv
import io
import math
import zipfile
from collections import defaultdict

from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .ine import CSV, LICENSE, number, read_rows, split_geo
from .provinces import COMMUNITIES
from .tls import GLOBALSIGN_R46

YEAR = 2025
SERIES_FROM = 2021  # the yearly series the tooltip prints (the survey asked it in 2013 and 2018, then every year)
CUT = 7  # "alta o muy alta": 7 to 10 out of 10 (the tables' note)
Z = 1.96  # a 95 % margin is Z standard errors
TOLERANCE = 0.001  # 0.1 points: INE publishes one decimal (71.65 shows as 71.6)
MICRODATA = "https://www.ine.es/ftp/microdatos/ecv/ecv_b2013/datos_{year}.zip"
# measure → (INE table, ECV variable)
TABLES = {"life_satisfaction": (74726, "PW010"), "social_trust": (74606, "PW191")}
# Eurostat's metadata for the Spanish EU-SILC (ilc_simsilc_es), Annex 3 "Sampling errors", sheet CALIBRATION_SHEET: INE's mean
# and standard error of each income variable for Spain, with the full design.
CALIBRATION = "https://ec.europa.eu/eurostat/cache/metadata/Annexes/ilc_simsilc_es_an_3.xlsx"
CALIBRATION_SHEET = "Cross sectional data_Country"
# variable → its file in the microdata: total disposable household income (one per household, weight DB090) and
# cash employee income (per person with some, weight PB040; people of one household share a cluster).
CALIBRATION_VARIABLES = {"HY020": "h", "PY010G": "p"}
CALIBRATION_TOLERANCE = 1e-4  # relative: our mean and the annex's agree to 0.01 %
# DB040 (NUTS 2 region) → INE community code (provinces.COMMUNITIES).
NUTS2 = {
    "ES11": "12", "ES12": "03", "ES13": "06", "ES21": "16", "ES22": "15", "ES23": "17", "ES24": "02", "ES30": "13",
    "ES41": "07", "ES42": "08", "ES43": "11", "ES51": "09", "ES52": "10", "ES53": "04", "ES61": "01", "ES62": "14",
    "ES63": "18", "ES64": "19", "ES70": "05",
}
NATION = "nation"


def estimate(people) -> dict:
    """The weighted share of people with y = 1 (or the weighted mean of any y) and its standard error, from (household,
    weight, y) triples.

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


def design_effect(annex: dict[str, dict], ours: dict[str, dict]) -> dict:
    """The design effect of the survey: for each calibration variable, INE's standard error (`annex`: variable →
    {mean, se}) squared over ours with households as clusters (`ours`: variable → estimate()); `deff` is the larger.
    Fails if a mean differs from the annex's by more than CALIBRATION_TOLERANCE, which would mean we are not
    estimating the same thing."""
    out = {}
    for var in CALIBRATION_VARIABLES:
        a, e = annex[var], ours[var]
        if abs(e["share"] / a["mean"] - 1) > CALIBRATION_TOLERANCE:
            raise RuntimeError(f"design effect: {var} mean {e['share']:.2f} from the microdata, {a['mean']:.2f} in the "
                               "Eurostat annex")
        out[var] = {"mean": round(a["mean"], 2), "se_ine": round(a["se"], 3), "se_households": round(e["se"], 3),
                    "deff": round((a["se"] / e["se"]) ** 2, 4)}
    return {"variables": out, "deff": max(v["deff"] for v in out.values())}


def annex_errors(rows: list[list[str | None]]) -> tuple[int, dict[str, dict]]:
    """(survey year, variable → {mean, se}) of the annex's CALIBRATION_SHEET: a row "YEAR | 2024" and rows
    "name | (HY020) | mean | n before imputation | n after | standard error"."""
    year, out = None, {}
    for r in rows:
        cells = [(c or "").strip() for c in r] + [""] * 6
        if cells[0] == "YEAR" and cells[1]:
            year = int(float(cells[1]))
        var = cells[1].strip("()")
        if var in CALIBRATION_VARIABLES and cells[2] and cells[5]:
            out[var] = {"mean": float(cells[2]), "se": float(cells[5])}
    missing = sorted(set(CALIBRATION_VARIABLES) - set(out))
    if year is None or missing:
        raise RuntimeError(f"Eurostat annex: no survey year or no row for {missing}")
    return year, out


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


def inner_csv(outer: zipfile.ZipFile, year: int, kind: str) -> csv.DictReader:
    """The rows of one file of a year's microdata (`kind`: d households, h household details, p adults), a CSV in
    ECV_T<kind>_<year>.zip inside the outer zip."""
    inner = zipfile.ZipFile(io.BytesIO(outer.read(f"ECV_T{kind}_{year}.zip")))
    data = inner.read(f"CSV/esudb{year % 100:02d}{kind}.csv")
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline=""))


def rest_of(triples: dict[str, list], code: str) -> list:
    """The people of every community but `code`."""
    return [t for c, ts in triples.items() if c not in (code, NATION) for t in ts]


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
        "sample (people, households) and a standard error worked out here, with households as clusters; the shares "
        "they give must match the tables to 0.1 points. The file has no strata or census sections, so that error is "
        "multiplied by the square root of a design effect: INE's standard errors of two income means for Spain, with "
        "the full design (Eurostat, Spanish EU-SILC quality report, Annex 3, CC BY 4.0), squared over ours from the "
        "microdata of the annex's year.",
        used_for=["Life satisfaction lens", "Trust in others lens", "Unciv: the wellbeing trait"],
    )

    def _table_file(self, table: int) -> str:
        return f"{table}.csv"

    @staticmethod
    def _zip_file(year: int = YEAR) -> str:
        return f"datos_{year}.zip"

    @staticmethod
    def _annex_file() -> str:
        return CALIBRATION.rsplit("/", 1)[1]

    def annex(self) -> tuple[int, dict[str, dict]]:
        sheet = sheets(self.raw_dir / self._annex_file(), {CALIBRATION_SHEET}).get(CALIBRATION_SHEET)
        if sheet is None:
            raise RuntimeError(f"{self.id}: the Eurostat annex has no sheet {CALIBRATION_SHEET!r}")
        return annex_errors(sheet)

    def fetch(self, force=False):
        for table, _ in TABLES.values():
            self.download(CSV.format(table=table), self._table_file(table), force=force)
        self.download(MICRODATA.format(year=YEAR), self._zip_file(), force=force, expect_binary=True)
        self.download(CALIBRATION, self._annex_file(), force=force, expect_binary=True, cafile=GLOBALSIGN_R46)
        year, _ = self.annex()
        self.download(MICRODATA.format(year=year), self._zip_file(year), force=force, expect_binary=True)

    def microdata(self) -> tuple[dict[str, str], list[dict[str, str]]]:
        """(household → community code, the personal rows) of the YEAR microdata."""
        with zipfile.ZipFile(self.raw_dir / self._zip_file()) as outer:
            community = {}
            for r in inner_csv(outer, YEAR, "d"):
                region = r["DB040"].strip()
                if region not in NUTS2:
                    raise RuntimeError(f"{self.id}: household {r['DB030']} in unknown region {region!r}")
                community[r["DB030"].strip()] = NUTS2[region]
            keep = ["PB030", "PB040", *(f"{v}{s}" for _, v in TABLES.values() for s in ("", "_F"))]
            people = [{k: r[k] for k in keep} for r in inner_csv(outer, YEAR, "p")]
        return community, people

    def calibration(self) -> dict:
        """design_effect() of the annex against the microdata of its year, with that year."""
        year, annex = self.annex()
        with zipfile.ZipFile(self.raw_dir / self._zip_file(year)) as outer:
            weight = {r["DB030"].strip(): float(r["DB090"]) for r in inner_csv(outer, year, "d")}
            rows = {"h": [], "p": []}
            for r in inner_csv(outer, year, "h"):
                if r["HY020"].strip():
                    rows["h"].append((r["HB030"].strip(), weight[r["HB030"].strip()], float(r["HY020"])))
            for r in inner_csv(outer, year, "p"):
                if r["PY010G"].strip() and float(r["PY010G"]) != 0:
                    rows["p"].append((r["PB030"].strip()[:-2], float(r["PB040"]), float(r["PY010G"])))
        ours = {var: estimate(rows[kind]) for var, kind in CALIBRATION_VARIABLES.items()}
        return {"year": year, **design_effect(annex, ours)}

    def process(self):
        community, people = self.microdata()
        calibration = self.calibration()
        inflate = math.sqrt(calibration["deff"])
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
                se = e["se"] * inflate
                out[code] = {"share": published, "micro_share": round(e["share"], 5), "n": e["n"],
                             "households": e["households"], "se_households": round(e["se"], 5), "se": round(se, 5),
                             "margin": round(Z * se, 5),
                             "series": {y: v for y, v in sorted(series[code].items()) if int(y) >= SERIES_FROM}}
                if code != NATION:
                    r = estimate(rest_of(triples, code))
                    out[code]["rest"] = {"micro_share": round(r["share"], 5), "se": round(r["se"] * inflate, 5)}
            nation = out.pop(NATION)
            nation.pop("margin")
            measures[key] = {"variable": var, "table": table, "nation": nation, "communities": out}
        return {
            "vintage": f"INE Encuesta de Condiciones de Vida {YEAR}",
            "_files": [*(self._table_file(t) for t, _ in TABLES.values()), self._zip_file(), self._annex_file(),
                       *([self._zip_file(calibration["year"])] if calibration["year"] != YEAR else [])],
            "year": YEAR, "latest_published": latest, "design_effect": calibration, "measures": measures,
        }

"""INE's age-specific rates behind the game tab «Una vida» (pipeline/build/spain_vida.py; DECISIONS F285, E665-E667).

A life is drawn from the rates INE publishes by province, sex, year and single age, not from a spread put around an
average: first-marriage rates (Indicadores Demográficos Básicos, table 1469), fertility rates by birth order (table
1466) and the abridged provincial mortality tables (27152 for 1975-1990, 27155 from 1991). The averages INE computes
from them are the figures the tab shows next to each step: mean age at first marriage (1464), the period
first-marriage index (1463), children per woman by order (1478), mean age at maternity by order (1581), the share of
births to unmarried mothers (1481), the sex ratio at birth (1522) and life expectancy at birth (the tables' own e0).

The checks that make the numbers safe to draw from:

* Completeness: every province, sex, year and age (or age group) is present. A CSV that INE served cut short (seen on
  2026-12-04 with 27155, 42 of its 75 MB and no error) fails here, and fetch() already refuses a file that does not
  end with a line break.
* A province-year with no order-specific fertility (INE leaves 17 of them blank: 1978, 1986 and 2007) is filled from
  the province's all-orders rate and Spain's order shares at that age and year (E666); `filled` lists them.
* The age rates add up to INE's own indexes: Σ 1469/1000 = 1463 and Σ 1466/1000 = 1478 for every province, sex or
  order and year, to within INE's rounding of the index to two decimals.
* Mortality groups are contiguous from age 0 and end in one open group, whichever of 95+, 90+, 85+ or 80+ carries
  the values (Ceuta and Melilla close earlier).

INE serves twins of some tables (67225 = 1466, 67227 ≈ 1478, 77116 = 1581, 67235 ≈ 27155): the old ids are used, as
ine_esperanza_vida does with 1485.
"""

from __future__ import annotations

import re

from ...core.source import SourceInfo
from .ine import CSV, LICENSE, PROVINCES, number, read_rows, stream_rows, split_geo
from .ine_daily import IneTables
from .tls import FNMT_COMPONENTES

FIRST = 1975  # the first birth year: INE has no provincial rates before 1975 (marriage from 1976)
SEXES = {"Mujeres": "f", "Hombres": "m"}
ORDERS = {"Todos": "all", "Primero": "1", "Segundo": "2", "Tercero": "3", "Cuarto y más": "4"}
BIRTH_ORDERS = ("1", "2", "3", "4")
MARRIAGE_AGES = (14, 60)  # «Menos de 15 años» counts as 14, «60 y más años» as 60 (E667)
FERTILITY_AGES = (15, 49)  # «15 y menos años» as 15, «49 y más años» as 49
# The abridged groups' first ages: 0, 1-4, 5-9 ... 90-94; the open group starts where the closed ones stop.
STARTS = (0, 1, *range(5, 100, 5))
INDEX_TOLERANCE = 0.006  # INE rounds its indexes to two decimals
NATION = "ES"


def age_of(label: str) -> int:
    """'Menos de 15 años' → 14, '15 y menos años' → 15, '60 y más años' → 60, '31 años' → 31."""
    t = label.strip()
    m = re.fullmatch(r"Menos de (\d+) años", t)
    if m:
        return int(m.group(1)) - 1
    m = re.fullmatch(r"(\d+)(?: y (?:más|menos))? años", t)
    if not m:
        raise ValueError(f"age label {label!r}")
    return int(m.group(1))


def group_of(label: str) -> tuple[int, int | None]:
    """A mortality age group: '0 años' → (0, 0), 'De 5 a 9 años' → (5, 9), '95 y más años' → (95, None)."""
    t = label.strip()
    m = re.fullmatch(r"De (\d+) a (\d+) años", t)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.fullmatch(r"(\d+) y más años", t)
    if m:
        return int(m.group(1)), None
    m = re.fullmatch(r"(\d+) años", t)
    if m:
        return int(m.group(1)), int(m.group(1))
    raise ValueError(f"age group {label!r}")


def geo_code(label: str) -> str | None:
    """A province's two-digit code, NATION for Spain's row, None for anything else."""
    if label.strip() == "Total Nacional":
        return NATION
    code = split_geo(label)[0]
    return code if code and len(code) == 2 else None


def schedule(groups: dict[tuple[int, int | None], dict[str, float]], where: str) -> dict:
    """One year's life table as the game reads it: {"q": [ₙqₓ ‰ of each closed group from age 0], "m": the open group's
    death rate ‰}. The closed groups must be contiguous from 0 and the open group must start right after them; a hole,
    a second open group or a closed group past the open one fails, naming `where`."""
    closed = {lo: (hi, v["q"]) for (lo, hi), v in groups.items() if hi is not None and v.get("q") is not None}
    opens = [lo for (lo, hi), v in groups.items() if hi is None and v.get("m") is not None]
    if len(opens) != 1:
        raise RuntimeError(f"{where}: {len(opens)} open age groups with a death rate, not one")
    lo = opens[0]
    want = [s for s in STARTS if s < lo]
    if sorted(closed) != want:
        raise RuntimeError(f"{where}: the closed age groups {sorted(closed)} are not 0 to {lo - 1} without a hole")
    for s, end in zip(want, [*want[1:], lo]):
        if closed[s][0] != end - 1:
            raise RuntimeError(f"{where}: age group {s}-{closed[s][0]} does not end where the next one starts")
    return {"q": [closed[s][1] for s in want], "m": groups[(lo, None)]["m"]}


def fill_orders(rates: dict, nation: dict, years: range) -> list[int]:
    """Fill, in place, the years of one province with no order-specific fertility: f_k(a) = f_all(a) · f_k(ES, a) /
    f_all(ES, a) (0 where Spain had no birth at that age). `rates`: {order: {year: [35 values]}}, with None for INE's
    blanks. Returns the years filled; a year with only some orders or ages blank fails."""
    filled = []
    for y in years:
        blank = [k for k in BIRTH_ORDERS if rates[k].get(y) is None or None in rates[k][y]]
        if not blank:
            continue
        if len(blank) != len(BIRTH_ORDERS) or any(v is not None for k in BIRTH_ORDERS for v in rates[k].get(y) or []):
            raise RuntimeError(f"fertility {y}: orders {blank} are partly blank")
        every, spain = rates["all"].get(y), nation["all"].get(y)
        if every is None or None in every or spain is None:
            raise RuntimeError(f"fertility {y}: no all-orders rate to fill the orders from")
        for k in BIRTH_ORDERS:
            share = [nation[k][y][a] / spain[a] if spain[a] else 0.0 for a in range(len(spain))]
            rates[k][y] = [round(f * s, 4) for f, s in zip(every, share)]
        filled.append(y)
    return filled


class IneVida(IneTables):
    info = SourceInfo(
        id="ine_vida",
        title="First-marriage, fertility and mortality rates by province, sex and age (Indicadores Demográficos "
        "Básicos, tables 1469, 1463, 1464, 1466, 1478, 1581, 1481 and 1522; provincial mortality tables 27152 and 27155)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dyngs/INEbase/es/operacion.htm?c=Estadistica_C&cid=1254736177003&menu=resultados"
                 "&idp=1254735573002",
        license=LICENSE,
        description="For every province, year from 1975 and single age: first-marriage rates by sex (1469), fertility "
        "rates by birth order (1466, the fourth and later together) and the abridged mortality tables by sex (27152 for "
        "1975-1990, 27155 from 1991), with the indicators INE computes from them: mean age at first marriage (1464), the "
        "period first-marriage index (1463), children per woman (1478) and mean age at maternity (1581) by order, the "
        "share of births to unmarried mothers (1481), the sex ratio at birth (1522) and life expectancy at birth. The "
        "age rates are checked against INE's own indexes.",
        used_for=["Game: «Una vida»"],
    )
    TABLES = {"marriage_rates": 1469, "marriage_index": 1463, "marriage_age": 1464, "fertility_rates": 1466,
              "fertility_index": 1478, "maternity_age": 1581, "unmarried": 1481, "sex_ratio": 1522,
              "mortality_1975": 27152, "mortality_1991": 27155}
    BIG = {"marriage_rates", "fertility_rates", "mortality_1975", "mortality_1991"}
    PROVINCES = tuple(PROVINCES)  # every province must be whole (a test narrows it)
    FIRST = FIRST

    def fetch(self, force=False):
        for table in self.TABLES.values():
            # ine.es chains to the FNMT's root, which the system bundle may lack
            path = self.download(CSV.format(table=table), self._file(table), force=force, cafile=FNMT_COMPONENTES)
            if not ends_whole(path):
                self.discard(self._file(table))
                raise RuntimeError(f"{self.id}: table {table} came back cut short (no final line break); run fetch again")

    def rows(self, key: str):
        path = self.raw_dir / self._file(self.TABLES[key])
        return stream_rows(path) if key in self.BIG else iter(read_rows(path))

    # --- the age rates -----------------------------------------------------------------------------------------------

    def by_age(self, key: str, width: int, ages: tuple[int, int], *, sex_col: int | None, order_col: int | None,
               age_col: int, year_col: int) -> dict:
        """{geo: {sex or order: {year: [rate ‰ per age from ages[0]]}}} of an age-rate table (None for INE's blanks)."""
        lo, hi = ages
        out: dict = {}
        for r in self.rows(key):
            if len(r) < width:
                raise RuntimeError(f"{self.id}: table {self.TABLES[key]} has a short row {r!r}")
            geo = geo_code(r[0])
            part = SEXES.get(r[sex_col].strip()) if sex_col is not None else ORDERS.get(r[order_col].strip())
            if not geo or not part:
                continue
            a = age_of(r[age_col])
            if not lo <= a <= hi:
                raise RuntimeError(f"{self.id}: table {self.TABLES[key]} age {r[age_col]!r} outside {lo}-{hi}")
            row = out.setdefault(geo, {}).setdefault(part, {}).setdefault(int(r[year_col]), [None] * (hi - lo + 1))
            row[a - lo] = number(r[width - 1])
        return out

    def marriage(self) -> dict:
        return self.by_age("marriage_rates", 5, MARRIAGE_AGES, sex_col=1, order_col=None, age_col=2, year_col=3)

    def fertility(self) -> dict:
        return self.by_age("fertility_rates", 5, FERTILITY_AGES, sex_col=None, order_col=2, age_col=1, year_col=3)

    def mortality(self) -> dict:
        """{province: {sex: {year: {"q", "m", "e0"}}}} from both mortality tables."""
        raw: dict = {}
        for key in ("mortality_1975", "mortality_1991"):
            for r in self.rows(key):
                if len(r) < 6:
                    raise RuntimeError(f"{self.id}: table {self.TABLES[key]} has a short row {r!r}")
                geo, sex, fn = geo_code(r[0]), SEXES.get(r[1].strip()), r[3].strip()
                field = {"Riesgo de muerte": "q", "Tasa de mortalidad": "m", "Esperanza de vida": "e0"}.get(fn)
                if not geo or geo == NATION or not sex or not field:
                    continue
                groups = raw.setdefault((geo, sex, int(r[4])), {})
                groups.setdefault(group_of(r[2]), {})[field] = number(r[5])
        out: dict = {}
        for (geo, sex, year), groups in raw.items():
            where = f"{self.id} mortality {geo} {sex} {year}"
            s = schedule(groups, where)
            e0 = groups.get((0, 0), {}).get("e0")
            if e0 is None:
                raise RuntimeError(f"{where}: no life expectancy at birth")
            out.setdefault(geo, {}).setdefault(sex, {})[year] = {**s, "e0": e0}
        return out

    # --- the indicators ----------------------------------------------------------------------------------------------

    def indicator(self, key: str, part_col: int | None, parts: dict | None) -> dict:
        """{geo: {part: {year: value}}} of a one-figure table (part "all" when it has no sex or order column)."""
        out: dict = {}
        for r in self.rows(key):
            geo = geo_code(r[0]) if r else None
            part = parts.get(r[part_col].strip()) if part_col is not None else "all"
            if geo and geo != NATION and part:
                out.setdefault(geo, {}).setdefault(part, {})[int(r[-2])] = number(r[-1])
        return out

    def process(self):
        mar, fer, mort = self.marriage(), self.fertility(), self.mortality()
        ind = {"mar_age": self.indicator("marriage_age", 1, SEXES), "mar_index": self.indicator("marriage_index", 1, SEXES),
               "icf": self.indicator("fertility_index", 1, ORDERS), "mat_age": self.indicator("maternity_age", 1, ORDERS),
               "unmarried": self.indicator("unmarried", None, None), "sex_ratio": self.indicator("sex_ratio", None, None)}
        last = latest_shared([mar, fer, mort, *ind.values()])
        first_mar = min(y for geo in mar.values() for s in geo.values() for y in s)
        provinces, filled = {}, {}
        for code in self.PROVINCES:
            where = f"{self.id} {code}"
            for name, table, parts, start in (("marriage", mar, SEXES.values(), first_mar),
                                              ("fertility", fer, ORDERS.values(), self.FIRST)):
                complete(table.get(code, {}), parts, range(start, last + 1), f"{where} {name}")
            complete(mort.get(code, {}), SEXES.values(), range(self.FIRST, last + 1), f"{where} mortality")
            filled_years = fill_orders(fer[code], fer[NATION], range(self.FIRST, last + 1))
            if filled_years:
                filled[code] = filled_years
            check_index(mar[code], ind["mar_index"].get(code, {}), SEXES.values(), range(first_mar, last + 1), f"{where} marriage")
            check_index(fer[code], ind["icf"].get(code, {}), ORDERS.values(), range(self.FIRST, last + 1), f"{where} fertility",
                        skip=set(filled_years))
            provinces[code] = {
                "mar": {s: {y: mar[code][s][y] for y in range(first_mar, last + 1)} for s in SEXES.values()},
                "fer": {k: {y: fer[code][k][y] for y in range(self.FIRST, last + 1)} for k in BIRTH_ORDERS},
                "mort": {s: {y: mort[code][s][y] for y in range(self.FIRST, last + 1)} for s in SEXES.values()},
                "ind": {k: {p: {y: v for y, v in by.items() if self.FIRST <= y <= last} for p, by in t.get(code, {}).items()}
                        for k, t in ind.items()},
            }
        return {
            "vintage": f"INE Indicadores Demográficos Básicos y Tablas de mortalidad, {self.FIRST}-{last}",
            "_files": self.files(),
            "first": self.FIRST,
            "last": last,
            "first_year": {"mar": first_mar, "fer": self.FIRST, "mort": self.FIRST},
            "starts": list(STARTS),
            "provinces": provinces,
            "filled": filled,
        }


def ends_whole(path) -> bool:
    """Whether a downloaded CSV ends with a line break (a cut-short response stops mid-row)."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        if f.tell() == 0:
            return False
        f.seek(-1, 2)
        return f.read(1) == b"\n"


def latest_shared(tables: list[dict]) -> int:
    """The latest year every table has for some province."""
    return min(max(y for geo in t.values() for part in geo.values() for y in part) for t in tables)


def complete(table: dict, parts, years: range, where: str) -> None:
    """Fail unless `table` ({part: {year: values}}) has every part and year, with no blank in the age rates (the
    fertility orders INE leaves blank are filled afterwards, so a year whose order cells are all blank passes)."""
    for p in parts:
        for y in years:
            v = table.get(p, {}).get(y)
            if v is None:
                raise RuntimeError(f"{where}: no {p} figures for {y} (a cut-short download? run fetch --force)")
            if isinstance(v, list) and None in v and not (p in BIRTH_ORDERS and all(x is None for x in v)):
                raise RuntimeError(f"{where}: {p} {y} has a blank age")


def check_index(rates: dict, index: dict, parts, years: range, where: str, skip: set[int] = frozenset()) -> None:
    """Fail when the age rates of a part and year don't add up to INE's index (Σ ‰ / 1000) within INDEX_TOLERANCE."""
    for p in parts:
        for y in years:
            idx = index.get(p, {}).get(y)
            if p in BIRTH_ORDERS and y in skip:
                continue
            if idx is None:
                raise RuntimeError(f"{where}: INE's index has no {p} figure for {y}")
            total = sum(rates[p][y]) / 1000
            if abs(total - idx) > INDEX_TOLERANCE:
                raise RuntimeError(f"{where}: the {p} rates of {y} add up to {total:.3f}, INE's index is {idx}")

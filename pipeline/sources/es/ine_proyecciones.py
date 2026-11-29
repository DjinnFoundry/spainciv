"""INE's population projections (Proyecciones de Población 2026-2076), from six keyless "csv_bdsc" tables.

A projection is a scenario, not a forecast: INE's methodology says the results "representan escenarios que se
producirían en el caso de que se cumplieran ciertas hipótesis" (https://ine.es/metodologia/t20/meto_propob_2026_2076.pdf).
It starts from INE's provisional population on 1 January 2026 (Estadística continua de población), whole numbers; later
years carry decimals so INE's tables add up. Provinces are projected to 2041, Spain to 2076; INE projects nothing below
the province, and its sensitivity scenarios exist for Spain only.

The tables (each checked: the provinces are INE's 52 and add up to Spain, Total = España + Extranjero, the years are
the edition's, every scenario label is known and the central scenario is table 36642's total):

* 36725: provinces and Spain × place of birth (Total / España / Extranjero) × 2026-2041
* 36752: share of the population aged 65+, 70+ … 100+ (in %), provinces and Spain × 2026-2041
* 36642: Spain × place of birth × 2026-2076
* 36652: Spain × the 8 sensitivity scenarios × sex × age × 2026-2076 (7 MB, read in a stream)
* 36649 and 36651: immigrations from abroad and emigrations abroad, Spain × sex × age × 2026-2075

The next edition (2028) gets new table ids and years: EDITION and PROVINCIAL_UNTIL make process fail until they are
updated (DECISIONS F75).
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from .ine import CSV, LICENSE, number, read_rows, split_geo, stream_rows
from .provinces import PROVINCES

EDITION = (2026, 2076)  # first and last year INE projects Spain
PROVINCIAL_UNTIL = 2041  # last year INE projects the provinces
PUBLISHED = "2026-06-17"
TABLES = {"birthplace": 36725, "older": 36752, "national_birthplace": 36642, "scenarios": 36652,
          "immigration": 36649, "emigration": 36651}
BIRTHPLACE = {"Total": "total", "España": "spain_born", "Extranjero": "abroad"}
OLD = "65 y más años"
ALL_AGES = "Todas las edades"
# INE's scenario labels (table 36652) → the map's ids, central first.
SCENARIOS = {
    "Central": "central", "Fecundidad alta": "fertility_high", "Fecundidad baja": "fertility_low",
    "Saldo migratorio alto": "migration_high", "Saldo migratorio bajo": "migration_low",
    "Fecundidad y saldo migratorio altos": "both_high", "Fecundidad y saldo migratorio bajos": "both_low",
    "Saldo migratorio nulo": "migration_zero",
}
TOLERANCE = 0.01  # people (or percentage points) of rounding INE's decimals may leave


class IneProyecciones(Source):
    info = SourceInfo(
        id="ine_proyecciones",
        title="Population projections 2026-2076 (Proyecciones de Población): provinces 2026-2041 and Spain 2026-2076, "
        "tables 36725, 36752, 36642, 36652, 36649 and 36651",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dynt3/inebase/es/index.htm?padre=6672",
        license=LICENSE,
        description="INE's projection of the resident population, published on 17 June 2026: a scenario of what would "
        "happen if current demographic trends (fertility, mortality, migration) held, not a forecast. It starts from "
        "INE's provisional population on 1 January 2026. For every province and Spain, 2026-2041: the population born "
        "in Spain and abroad (table 36725) and the share aged 65 and over (table 36752). For Spain only, 2026-2076: the "
        "population (table 36642), eight sensitivity scenarios of fertility and migration (table 36652) and the "
        "immigrations from abroad and emigrations abroad the central scenario assumes (tables 36649 and 36651). INE "
        "projects nothing below the province.",
        used_for=["Projected population lens", "Projected 65+ lens", "Migration scenarios of the projections panel"],
    )
    TABLES = TABLES
    EDITION = EDITION
    PROVINCIAL_UNTIL = PROVINCIAL_UNTIL
    PROVINCES = frozenset(PROVINCES)

    def _file(self, key: str) -> str:
        return f"{self.TABLES[key]}.csv"

    def fetch(self, force=False):
        for key, table in self.TABLES.items():
            self.download(CSV.format(table=table), self._file(key), force=force)

    def _fail(self, key: str, what: str):
        raise RuntimeError(f"{self.id}: table {self.TABLES[key]}: {what}")

    def _years(self, key: str, got, last: int) -> list[int]:
        want = list(range(self.EDITION[0], last + 1))
        if not want or sorted(got) != want:
            have = sorted(got)
            self._fail(key, f"years {have[:1]}…{have[-1:]} are not {self.EDITION[0]}-{last} (a new edition? see "
                       "DECISIONS F75)")
        return want

    def _series(self, key: str, by_year: dict[int, float], last: int) -> list[float]:
        """A {year: value} series as a list, its years checked to be the edition's from its first year to `last`."""
        return [by_year[y] for y in self._years(key, by_year, last)]

    def _birthplace(self):
        """{geo: {total, spain_born, abroad: {year: people}}} of table 36725 (geo "nation" for Total Nacional)."""
        out: dict[str, dict[str, dict[int, float]]] = {}
        for row in read_rows(self.raw_dir / self._file("birthplace")):
            if len(row) < 4:
                continue
            geo, place, year, value = (c.strip() for c in row[:4])
            code, name = split_geo(geo)
            key = BIRTHPLACE.get(place)
            v = number(value)
            if key is None or v is None:
                self._fail("birthplace", f"unexpected row {row[:4]}")
            if code is None and name != "Total Nacional":
                self._fail("birthplace", f"unknown geography {geo!r}")
            out.setdefault(code or "nation", {}).setdefault(key, {})[int(year)] = v
        return out

    def _older(self):
        """{geo: {year: share aged 65+}} of table 36752, from INE's per cent."""
        out: dict[str, dict[int, float]] = {}
        for row in read_rows(self.raw_dir / self._file("older")):
            if len(row) < 4 or row[0].strip() != OLD:
                continue
            code, name = split_geo(row[1])
            if code is None and name != "Total Nacional":
                self._fail("older", f"unknown geography {row[1]!r}")
            v = number(row[3])
            if v is None:
                self._fail("older", f"no value in {row[:4]}")
            out.setdefault(code or "nation", {})[int(row[2])] = round(v / 100, 8)
        return out

    def _flow(self, key: str) -> dict[int, float]:
        """Spain's yearly total of a migration flow (both sexes, all ages)."""
        out: dict[int, float] = {}
        for row in read_rows(self.raw_dir / self._file(key)):
            if len(row) >= 4 and row[0].strip() == "Total" and row[1].strip() == ALL_AGES:
                out[int(row[2])] = number(row[3])
        return out

    def _scenarios(self) -> dict[str, dict[int, float]]:
        out: dict[str, dict[int, float]] = {}
        for row in stream_rows(self.raw_dir / self._file("scenarios")):
            if len(row) < 5:
                continue
            label = row[0].strip()
            if label not in SCENARIOS:
                self._fail("scenarios", f"unknown scenario {label!r}")
            if row[1].strip() == "Total" and row[2].strip() == ALL_AGES:
                out.setdefault(SCENARIOS[label], {})[int(row[3])] = number(row[4])
        missing = [s for s in SCENARIOS.values() if s not in out]
        if missing:
            self._fail("scenarios", f"no scenarios {missing}")
        return out

    def process(self):
        first, last, until = self.EDITION[0], self.EDITION[1], self.PROVINCIAL_UNTIL
        birth = self._birthplace()
        older = self._older()
        if "nation" not in birth or "nation" not in older:
            self._fail("birthplace", "no Total Nacional rows")
        for key, table in (("birthplace", birth), ("older", older)):
            if set(table) - {"nation"} != self.PROVINCES:
                missing = sorted(self.PROVINCES - set(table))
                extra = sorted(set(table) - self.PROVINCES - {"nation"})
                self._fail(key, f"provinces missing {missing}, unknown {extra}")
        years = self._years("birthplace", birth["nation"]["total"], until)
        geos: dict[str, dict[str, list[float]]] = {}
        for geo, parts in birth.items():
            if set(parts) != set(BIRTHPLACE.values()):
                self._fail("birthplace", f"{geo}: birthplaces {sorted(parts)}")
            row = {k: self._series("birthplace", s, until) for k, s in parts.items()}
            for y, tot, es, ab in zip(years, row["total"], row["spain_born"], row["abroad"]):
                if abs(tot - es - ab) > TOLERANCE:
                    self._fail("birthplace", f"{geo} {y}: Total {tot} ≠ España {es} + Extranjero {ab}")
            row["old65"] = self._series("older", older[geo], until)
            geos[geo] = {k: row[k] for k in ("total", "spain_born", "abroad", "old65")}
        nation = geos.pop("nation")
        for k in BIRTHPLACE.values():
            for i, y in enumerate(years):
                s = sum(p[k][i] for p in geos.values())
                if abs(s - nation[k][i]) > TOLERANCE:
                    self._fail("birthplace", f"{k} {y}: the provinces add up to {s}, Spain is {nation[k][i]}")
        if any(v != int(v) for p in [*geos.values(), nation] for k in BIRTHPLACE.values() for v in p[k][:1]):
            self._fail("birthplace", f"the {first} base is not whole people")

        national = {}
        for k, s in self._birthplace_national().items():
            national[k] = self._series("national_birthplace", s, last)
        nyears = list(range(first, last + 1))
        for y, tot, es, ab in zip(nyears, national["total"], national["spain_born"], national["abroad"]):
            if abs(tot - es - ab) > TOLERANCE:
                self._fail("national_birthplace", f"{y}: Total {tot} ≠ España {es} + Extranjero {ab}")
        for i, y in enumerate(years):
            if abs(national["total"][i] - nation["total"][i]) > TOLERANCE:
                self._fail("national_birthplace", f"{y}: Spain {national['total'][i]}, table "
                           f"{self.TABLES['birthplace']} says {nation['total'][i]}")
        scen = {sid: self._series("scenarios", s, last) for sid, s in self._scenarios().items()}
        if any(abs(a - b) > TOLERANCE for a, b in zip(scen["central"], national["total"])):
            self._fail("scenarios", f"the central scenario is not table {self.TABLES['national_birthplace']}'s total")
        flows = {}
        for key in ("immigration", "emigration"):
            s = self._flow(key)
            flows[key] = self._series(key, s, last - 1)
        return {
            "vintage": f"INE Proyecciones de Población {first}-{last} (17 June 2026)",
            "_files": [self._file(k) for k in self.TABLES],
            "edition": [first, last],
            "published": PUBLISHED,
            "years": years,
            "provinces": dict(sorted(geos.items())),
            "nation": nation,
            "national": {"years": nyears, "scenarios": {sid: scen[sid] for sid in SCENARIOS.values()}, **flows},
        }

    def _birthplace_national(self) -> dict[str, dict[int, float]]:
        out: dict[str, dict[int, float]] = {}
        for row in read_rows(self.raw_dir / self._file("national_birthplace")):
            if len(row) < 3:
                continue
            key = BIRTHPLACE.get(row[0].strip())
            if key is None:
                self._fail("national_birthplace", f"unexpected row {row[:3]}")
            out.setdefault(key, {})[int(row[1])] = number(row[2])
        if set(out) != set(BIRTHPLACE.values()):
            self._fail("national_birthplace", f"birthplaces {sorted(out)}")
        return out

"""INE's Estadística de Migraciones y Cambios de Residencia (EMCR), which replaces the Estadística de Migraciones and
the Estadística de Variaciones Residenciales from 2021: who moved between provinces, and each municipality's and
province's balance of moves with the rest of Spain and with other countries (DECISIONS F80).

Three keyless CSV exports, semicolon-separated with Spanish thousands separators:

* 69742, moves between provinces by year, sex, province of origin and province of destination. Its header names
  both geography pairs the same ("Total Nacional;Provincias;Total Nacional;Provincias"); the first pair is the origin
  (INE's table groups 145602 Provincia de procedencia, 145603 Provincia de destino). The orientation is also checked
  against 69764: arrivals minus departures must be each province's interior balance, so swapped columns fail.
* 69767, the balances of every municipality by year, sex and type (total, interior, exterior). A municipality's
  interior balance is with every other Spanish municipality, its own province's too; summed over a province the moves
  inside it cancel, which leaves the province's balance with the other provinces (checked).
* 69764, the balances of every province by year, sex, age, nationality and type: Edad Total, Ambos sexos, and the
  nationality Total, Española or Extranjero.

The year is the latest one with figures in all three tables.
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from .ine import CSV, LICENSE, number, split_geo, stream_rows
from .provinces import PROVINCES

BOTH = "Ambos sexos"
KINDS = {"Saldo interior": "internal", "Saldo exterior": "abroad", "Saldo total": "total"}
NATIONALITIES = {"Total": "total", "Española": "spanish", "Extranjero": "foreign"}
FLOWS, MUNICIPAL, PROVINCIAL = 69742, 69767, 69764


def code_of(label: str) -> str | None:
    """The INE code of a geography cell: '42 Soria' → '42', '' or 'Total Nacional' → None."""
    return split_geo(label)[0] if label.strip() else None


def count(value: str, where: str) -> int | None:
    v = number(value)
    if v is not None and not float(v).is_integer():
        raise RuntimeError(f"{where}: {value!r} is not a whole number of people")
    return None if v is None else int(v)


class IneMigraciones(Source):
    info = SourceInfo(
        id="ine_migraciones",
        title="Migration and changes of residence (EMCR): moves between provinces (table 69742) and migration "
        "balances by municipality (69767) and by province and nationality (69764)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177098&idp=1254735573002",
        license=LICENSE,
        description="INE's statistic of migrations and changes of residence, built from the changes of address in the "
        "municipal registers (Padrón) since 2021: the people who moved from each province to each other one in a "
        "year, and the balance (arrivals minus departures) of every municipality and province with the rest of Spain "
        "(interior) and with other countries (exterior), the provinces' split by Spanish and foreign nationality. The "
        "map uses the latest year in all three tables. INE's earlier migration statistic (2008-2021) counts in another "
        "way and is not joined to it.",
        used_for=["Migration lenses (moves within Spain, moves from abroad, between provinces)"],
    )
    TABLES = (FLOWS, MUNICIPAL, PROVINCIAL)

    def _file(self, table: int) -> str:
        return f"{table}.csv"

    def fetch(self, force=False):
        for table in self.TABLES:
            self.download(CSV.format(table=table), self._file(table), force=force)

    def _rows(self, table: int):
        yield from stream_rows(self.raw_dir / self._file(table))

    def _flows(self) -> dict[str, dict[str, dict[str, int]]]:
        """year → origin → destination → people, both sexes, province pairs only (the totals are left out)."""
        out: dict[str, dict[str, dict[str, int]]] = {}
        for row in self._rows(FLOWS):
            if len(row) < 7 or row[4].strip() != BOTH:
                continue
            orig, dest = code_of(row[1]), code_of(row[3])
            if not orig or not dest:
                continue  # a total row
            n = count(row[6], f"table {FLOWS} {orig}→{dest} {row[5]}")
            if n is None:
                raise RuntimeError(f"table {FLOWS}: no figure for {orig}→{dest} in {row[5].strip()}")
            out.setdefault(row[5].strip(), {}).setdefault(orig, {})[dest] = n
        return out

    def _municipal(self) -> dict[str, dict[str, dict[str, int | None]]]:
        """year → municipality → {internal, abroad} (None for a blank), both sexes."""
        out: dict[str, dict[str, dict[str, int | None]]] = {}
        for row in self._rows(MUNICIPAL):
            if len(row) < 7 or row[3].strip() != BOTH:
                continue
            code, kind = code_of(row[2]), KINDS.get(row[4].strip())
            if not code or kind not in ("internal", "abroad"):
                continue
            if len(code) != 5:
                raise RuntimeError(f"table {MUNICIPAL}: municipality code {code!r} in {row[2]!r}")
            out.setdefault(row[5].strip(), {}).setdefault(code, {})[kind] = count(row[6], f"table {MUNICIPAL} {code}")
        return out

    def _provincial(self) -> dict[str, dict[str, dict[str, dict[str, int]]]]:
        """year → province → {internal, abroad} → {total, spanish, foreign}: all ages, both sexes."""
        out: dict[str, dict[str, dict[str, dict[str, int]]]] = {}
        for row in self._rows(PROVINCIAL):
            if len(row) < 8 or row[2].strip() != "Total" or row[4].strip() != BOTH:
                continue
            code, nat, kind = code_of(row[1]), NATIONALITIES.get(row[3].strip()), KINDS.get(row[5].strip())
            if not code or not nat or kind not in ("internal", "abroad"):
                continue
            n = count(row[7], f"table {PROVINCIAL} {code}")
            if n is not None:
                out.setdefault(row[6].strip(), {}).setdefault(code, {}).setdefault(kind, {})[nat] = n
        return out

    def process(self):
        flows, municipal, provincial = self._flows(), self._municipal(), self._provincial()
        common = set(flows) & set(municipal) & set(provincial)
        if not common:
            raise RuntimeError(f"{self.id}: no year in all three tables ({sorted(flows)}, {sorted(municipal)}, "
                               f"{sorted(provincial)})")
        year = max(common)
        return {
            "vintage": f"INE Estadística de Migraciones y Cambios de Residencia, {year}",
            "_files": [self._file(t) for t in self.TABLES],
            "year": int(year),
            "years": sorted(int(y) for y in common),
            **checked(flows[year], municipal[year], provincial[year], year),
        }


def checked(flows: dict, municipal: dict, provincial: dict, year: str) -> dict:
    """The year's flows, provinces and municipalities, once their figures add up as the tables promise; a table that
    does not (swapped origin and destination, a blank, a missing province) raises."""
    codes = sorted(PROVINCES)
    unknown = sorted((set(flows) | {d for row in flows.values() for d in row} | set(provincial)
                      | {m[:2] for m in municipal}) - set(PROVINCES))
    if unknown:
        raise RuntimeError(f"EMCR {year}: province codes outside the 52 provinces: {unknown}")
    matrix = {o: {d: (flows.get(o, {}).get(d, 0) if o != d else 0) for d in codes} for o in codes}
    if any(flows.get(o, {}).get(o) for o in codes):
        raise RuntimeError(f"table {FLOWS} {year}: moves from a province to itself")
    missing = [o for o in codes if set(flows.get(o, {})) | {o} != set(codes)]
    if missing:
        raise RuntimeError(f"table {FLOWS} {year}: provinces without a row for every destination: {missing}")
    blank = sorted(c for c, m in municipal.items() if m.get("internal") is None or m.get("abroad") is None)
    if blank:
        raise RuntimeError(f"table {MUNICIPAL} {year}: municipalities without a balance: {blank[:10]}")
    provinces = {}
    for p in codes:
        rec = provincial.get(p, {})
        for kind in ("internal", "abroad"):
            parts = rec.get(kind, {})
            if set(parts) != set(NATIONALITIES.values()):
                raise RuntimeError(f"table {PROVINCIAL} {year} {p}: {kind} balance lacks {sorted(set(NATIONALITIES.values()) - set(parts))}")
            if parts["spanish"] + parts["foreign"] != parts["total"]:
                raise RuntimeError(f"table {PROVINCIAL} {year} {p}: Spanish + foreign {kind} ≠ total")
        arrivals = sum(matrix[o][p] for o in codes)
        departures = sum(matrix[p].values())
        if arrivals - departures != rec["internal"]["total"]:
            raise RuntimeError(f"EMCR {year} {p}: arrivals − departures of table {FLOWS} ({arrivals} − {departures}) ≠ "
                               f"the interior balance of table {PROVINCIAL} ({rec['internal']['total']}); are origin "
                               "and destination swapped?")
        for kind in ("internal", "abroad"):
            local = sum(m[kind] for c, m in municipal.items() if c[:2] == p)
            if local != rec[kind]["total"]:
                raise RuntimeError(f"EMCR {year} {p}: its municipalities' {kind} balances add up to {local}, table "
                                   f"{PROVINCIAL} says {rec[kind]['total']}")
        provinces[p] = {k: dict(rec[k]) for k in ("internal", "abroad")}
    net = sum(p["internal"]["total"] for p in provinces.values())
    if net:
        raise RuntimeError(f"EMCR {year}: the provinces' interior balances add up to {net}, not 0")
    return {
        "flows": matrix,
        "provinces": provinces,
        "municipalities": {c: {"internal": m["internal"], "abroad": m["abroad"]} for c, m in sorted(municipal.items())},
    }

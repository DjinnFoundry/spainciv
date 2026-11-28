"""Tourist dwellings by municipality: INE's experimental statistic "Medición del número de viviendas turísticas en
España y su capacidad" (table 39363), which counts the dwellings listed on the big holiday-rental platforms (Airbnb,
Booking, Vrbo), matched to the cadastre, twice a year (February/May and August/November)."""

from __future__ import annotations

from ...core.source import SourceInfo
from .ine import LICENSE, IneTable, number, read_rows, split_geo

MEASURES = {"Viviendas turísticas": "dwellings", "Plazas": "places"}


def iso_period(period: str) -> str:
    """'2026M05' → '2026-05'."""
    return period.replace("M", "-")


def year_before(periods: list[str], period: str) -> str | None:
    """The period of the same month a year before `period` ('2026M05' → '2025M05'), if the table has it."""
    year, month = period.split("M")
    prev = f"{int(year) - 1}M{month}"
    return prev if prev in periods else None


def dwellings(rows: list[list[str]], period: str) -> tuple[dict[str, float | None], dict[str, float | None]]:
    """({province code: dwellings}, {measure: Spain's total}) of one period: the rows with a province and no
    municipality, and the national row."""
    provinces: dict[str, float | None] = {}
    nation: dict[str, float | None] = {}
    for nat, comm, prov, muni, measure, per, value in (r[:7] for r in rows if len(r) >= 7):
        key = MEASURES.get(measure.strip())
        if per != period or key is None or muni:
            continue
        if prov:
            code, _ = split_geo(prov)
            if key == "dwellings" and code and len(code) == 2:
                provinces[code] = number(value)
        elif not comm and nat.strip() == "Total Nacional":
            nation[key] = number(value)
    return dict(sorted(provinces.items())), nation


class IneViviendasTuristicas(IneTable):
    info = SourceInfo(
        id="ine_viviendas_turisticas",
        title="Tourist dwellings and their places by municipality (INE experimental statistic), table 39363",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=39363",
        license=LICENSE,
        description="Dwellings offered as tourist rentals on the main online platforms and their places (beds), by "
        "municipality, from INE's experimental statistic on tourist dwellings (web scraping matched to the cadastre). "
        "The latest period is used; Spain's figure is INE's national total.",
        used_for=["Tourist dwellings lens", "Party index lens", "What's new"],
    )
    TABLE = 39363

    def process(self):
        rows = read_rows(self.raw_dir / self._file())
        periods = sorted({r[5] for r in rows if len(r) >= 7})
        period = periods[-1]
        munis: dict[str, dict] = {}
        for *_, muni, measure, per, value in (r[:7] for r in rows if len(r) >= 7):
            key = MEASURES.get(measure.strip())
            if per != period or key is None:
                continue
            code, _ = split_geo(muni) if muni else (None, "")
            if code and len(code) == 5:
                munis.setdefault(code, {})[key] = number(value)
        provinces, nation = dwellings(rows, period)
        total = sum(m.get("dwellings") or 0 for m in munis.values())
        if not nation.get("dwellings") or abs(total - nation["dwellings"]) > 0.01 * nation["dwellings"]:
            raise RuntimeError(f"table {self.TABLE} {period}: municipalities add up to {total}, Spain {nation}")
        prev = year_before(periods, period)
        previous = None
        if prev:
            prev_provinces, prev_nation = dwellings(rows, prev)
            previous = {"period": iso_period(prev), "nation": prev_nation, "provinces": prev_provinces}
        return {"vintage": f"INE viviendas turísticas, {iso_period(period)}", "_files": [self._file()],
                "period": iso_period(period), "municipalities": munis, "nation": nation, "provinces": provinces,
                "previous": previous}

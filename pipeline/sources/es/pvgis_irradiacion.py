"""PVGIS 5.3: average annual global irradiation on a horizontal plane, 2005-2023, from SARAH-3 (EC Joint Research
Centre).

A classic little-endian TIFF of 2,600 × 2,450 pixels of 0.05° (65° W to 65° E, 65° N down to 57.5° S), float64,
uncompressed, one row per strip, −9999 at sea. `process` reads the two windows of rasters.py with core/tiff.py and
rounds to whole kWh/m². Rules: DECISIONS.md F61.
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from .rasters import WINDOWS, windows

RECORD = "https://research-data.ec.europa.eu/records/jv0e3-0jb48"
FILE = "PVGIS53_annual_irradiation_horizontal_Sarah3_2005_2023.tif"
URL = f"https://research-data.ec.europa.eu/api/records/jv0e3-0jb48/files/{FILE}/content"
PERIOD = [2005, 2023]
VINTAGE = "PVGIS 5.3, PVGIS-SARAH3, 2005-2023"


class PvgisIrradiacion(Source):
    info = SourceInfo(
        id="pvgis_irradiacion",
        title="PVGIS 5.3: average annual solar irradiation on a horizontal plane, 2005-2023 (PVGIS-SARAH3)",
        publisher="European Commission, Joint Research Centre (PVGIS © European Union, 2001-2026)",
        homepage=RECORD,
        license="CC BY 4.0 (DOI 10.2905/JRC.A6GJ5R0)",
        description="Mean yearly global horizontal irradiation in kWh/m², computed by PVGIS from the SARAH-3 satellite "
        "record for 2005-2023, on a 0.05° grid (about 5 km), land only. Satellite irradiance, not station sunshine "
        "hours. The map averages it over the land of each hex.",
        used_for=["Solar irradiation lens", "Energy advisor: wind, sun and capacity by province",
                  "«Where would you move?» panel", "«Pon tu parque» panel"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        wins = windows(self.raw_dir / FILE, 0, 0, WINDOWS)
        step = round(wins[0]["dlat"], 6)
        return {"vintage": VINTAGE, "_files": [FILE], "level": 0, "step": step, "full_step": step, "period": PERIOD,
                "radiation_db": "PVGIS-SARAH3", "windows": wins}

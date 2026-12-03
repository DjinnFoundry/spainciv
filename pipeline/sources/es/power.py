"""Spain's power plants: powerplantmatching (peninsula, Balearics, Ceuta, Melilla) and OpenStreetMap (Canary Islands).

PPM_FIXES and OSM_FIXES correct, by hand and each with its source, the rows the map would otherwise get wrong: a plant
listed twice, a plant geocoded to the wrong place, a misspelt name. `process` fails if a fix no longer matches a row
(the pinned commit or the OpenStreetMap download changed), so none goes stale unnoticed. DECISIONS.md F63.
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse

from ...core.source import Source, SourceInfo

PPM_COMMIT = "2889ad9d1754a7ee4368b9282d7af835bf572ca2"
PPM_URL = f"https://raw.githubusercontent.com/PyPSA/powerplantmatching/{PPM_COMMIT}/powerplants.csv"
PPM_FILE = "powerplants.csv"
YEAR = 2026  # a unit with DateOut in or before this year is retired; one with DateIn after it is not built yet
# powerplantmatching (Fueltype, Technology) → our fuel. Anything else (waste, heat or hydrogen storage) is left out.
# Biomass is kept for the renewable capacity lens; the map's resources (spain_resources.RANK) do not show it.
PPM_FUEL = {"Nuclear": "nuclear", "Hard Coal": "coal", "Lignite": "coal", "Natural Gas": "gas", "Oil": "oil",
            "Wind": "wind", "Solar": "solar", "Battery": "battery", "Solid Biomass": "biomass"}
OVERPASS = "https://overpass-api.de/api/interpreter?data="
CANARIES_BBOX = (27.5, -18.3, 29.5, -13.3)  # south, west, north, east
OSM_QUERY = (f'[out:json][timeout:90];nwr["power"="plant"]({",".join(map(str, CANARIES_BBOX))});out center tags;')
OSM_FILE = "osm_canarias_power_plants.json"
OSM_FUEL = {"diesel": "oil", "oil": "oil", "gas": "gas", "hydro": "hydro", "wind": "wind", "solar": "solar",
            "battery": "battery"}
# powerplantmatching rows by name → None (drop the row) or the fields to change, with the reason and its source.
PPM_FIXES = {
    # GEM G100000911588, geocoded to Granada (-3.6705, 37.1392). It is the wind part of Gorona del Viento on El
    # Hierro, which OpenStreetMap already lists (relation 12338443, 11.5 MW).
    "El Hierro Hidroeolico Wind Farm": None,
    # GEM G100000806862-64, 3.4 km from Cifuentes Trillo Solar Farm (GEM G100000827606), also 626 MW and from 2023:
    # both are Solaria's 626 MW Cifuentes-Trillo complex ("Europe's largest PV plant takes shape in Spain",
    # pv-magazine, 26 April 2021).
    "Trillo Node Solar Farm": None,
    # GEM G100000914352, geocoded to Granada like the El Hierro row. The farm is in Agüimes and Ingenio, Gran Canaria
    # (BOE-B-2020-3737, expediente ER15/0066); OpenStreetMap has no capacity for it. Placed at the centre of Agüimes
    # (SIANE municipality 35002).
    "Montana De Arinaga Wind Farm": {"name": "Montaña De Arinaga Wind Farm", "lon": -15.4461, "lat": 27.90658},
}
# OpenStreetMap elements by "type/id" → the fields to change.
OSM_FIXES = {
    "way/190821715": {"name": "Central hidroeléctrica El Mulato"},  # tagged "Hidroélectric El Mulato"
}
MW = re.compile(r"^\s*([\d.,]+)\s*(GW|MW|kW)\s*$", re.IGNORECASE)


def mw_of(text: str | None) -> float | None:
    """OSM's plant:output:electricity ('697 MW', '800 kW', '1,2 GW') in MW; None for 'yes' or blanks."""
    m = MW.match(text or "")
    if not m:
        return None
    value = float(m.group(1).replace(",", "."))
    return value * {"gw": 1000, "mw": 1, "kw": 0.001}[m.group(2).lower()]


def osm_fuel(tags: dict) -> str | None:
    """Our fuel for an OSM power=plant. Hydro with plant:method=water-pumped-storage (or a plant:storage tag) is
    pumped storage, as powerplantmatching files it: Gorona del Viento's hydro plant on El Hierro (way 140682784)."""
    fuel = OSM_FUEL.get((tags.get("plant:source") or "").split(";")[0])
    if fuel == "hydro" and ("pumped" in (tags.get("plant:method") or "") or "plant:storage" in tags):
        return "pumped_storage"
    return fuel


def osm_name(element: dict) -> str:
    t = element.get("tags", {})
    name = t.get("name") or t.get("operator") or f"OSM {element['type']} {element['id']}"
    return name[:1].upper() + name[1:]  # 'parque eólico Punta Teno'


def apply_fixes(plants: list[dict], fixes: dict, key) -> list[dict]:
    """`plants` with `fixes` applied (by key(plant)); a ValueError when a fix matches no plant."""
    unused = set(fixes)
    out = []
    for p in plants:
        k = key(p)
        if k in fixes:
            unused.discard(k)
            if fixes[k] is None:
                continue
            p = {**p, **fixes[k]}
        out.append(p)
    if unused:
        raise ValueError(f"power_plants_es: fixes that match no plant: {sorted(unused)}")
    return out


def ppm_fuel(row: dict) -> str | None:
    if row["Fueltype"] == "Hydro":
        return "pumped_storage" if row["Technology"] == "Pumped Storage" else "hydro"
    return PPM_FUEL.get(row["Fueltype"])


def year(text: str) -> int | None:
    return int(float(text)) if text else None


class PowerPlantsEs(Source):
    info = SourceInfo(
        id="power_plants_es",
        title="Power plants in Spain (powerplantmatching; OpenStreetMap for the Canary Islands)",
        publisher="PyPSA powerplantmatching (KIT and contributors); OpenStreetMap contributors",
        homepage="https://github.com/PyPSA/powerplantmatching",
        license="powerplantmatching data: CC BY 4.0; OpenStreetMap: ODbL 1.0",
        description="Every power plant powerplantmatching lists in Spain (a merge of ENTSO-E, GEM, OPSD, JRC and other "
        "registers), with its fuel, capacity, location and commissioning and retirement years, pinned to commit "
        f"{PPM_COMMIT[:9]}. On the Canary Islands it has only two wind farms, both placed in Granada: the one on El "
        "Hierro is left out (OpenStreetMap already lists it) and the Arinaga one is moved to Agüimes. One solar complex "
        "listed twice (Cifuentes-Trillo, 626 MW) is counted once. The rest of the Canary plants come from "
        "OpenStreetMap's power=plant objects that state their capacity.",
        used_for=["Power plants on the map (resources)", "Renewable capacity lens", "«Pon tu parque» panel"],
    )

    def fetch(self, force=False):
        self.download(PPM_URL, PPM_FILE, force=force)
        self.download(OVERPASS + urllib.parse.quote(OSM_QUERY), OSM_FILE, force=force)

    def process(self):
        plants = []
        text = (self.raw_dir / PPM_FILE).read_text(encoding="utf-8")
        for r in csv.DictReader(io.StringIO(text)):
            fuel = ppm_fuel(r) if r["Country"] == "Spain" else None
            if not fuel or not r["lat"] or not r["Capacity"]:
                continue
            start, end = year(r["DateIn"]), year(r["DateOut"])
            if (end and end <= YEAR) or (start and start > YEAR):
                continue
            plants.append({"name": r["Name"], "fuel": fuel, "mw": float(r["Capacity"]), "lon": float(r["lon"]),
                           "lat": float(r["lat"]), "year": start, "offshore": r["Technology"] == "Offshore",
                           "source": "ppm"})
        plants = apply_fixes(plants, PPM_FIXES, lambda p: p["name"])
        osm = []
        for e in json.loads((self.raw_dir / OSM_FILE).read_text())["elements"]:
            t = e.get("tags", {})
            fuel = osm_fuel(t)
            mw = mw_of(t.get("plant:output:electricity"))
            pos = e.get("center") or e
            if not fuel or not mw or "lat" not in pos:
                continue
            osm.append({"name": osm_name(e), "fuel": fuel, "mw": mw, "lon": pos["lon"], "lat": pos["lat"],
                        "year": None, "offshore": False, "source": "osm", "osm": f"{e['type']}/{e['id']}"})
        plants += [{k: v for k, v in p.items() if k != "osm"}
                   for p in apply_fixes(osm, OSM_FIXES, lambda p: p["osm"])]
        return {"vintage": f"powerplantmatching {PPM_COMMIT[:9]}; OpenStreetMap (Canary Islands)",
                "_files": [PPM_FILE, OSM_FILE], "year": YEAR, "plants": plants}

"""Gas and oil pipelines in Spain, the firm capacity of its LNG terminals and border points, and where the terminals
are (DECISIONS F119-F122).

`osm_tuberias` is one cached Overpass query: every OpenStreetMap man_made=pipeline way in Spain whose `substance` is a
hydrocarbon (gas, natural_gas, oil, fuel, petroleum, crude_oil), its line simplified to about 50 m, with seven tags.
Ways without `substance` are left out: the few that look like gas or oil lines add up to almost no length.

`entsog_capacidad` is the firm technical capacity that Enagás GTS (ENTSOG operator ES-TSO-0006) declares on the
ENTSOG Transparency Platform for one day, DAY, pinned here so a refetch asks for the same day. Only the LNG entry
points (LNG-*) and the interconnection points (ITP-*) are kept; the virtual trading points (TVB, PVB), the aggregated
storage (UGS), production (PRD) and final-customer (FNC) points are not places on a map. ENTSOG's terms of use ask
for the citation "ENTSOG TP [DD-MM-YYYY] https://transparency.entsog.eu/", which is the vintage.

`wikidata_gnl` is one Wikidata query for the regasification terminals in Spain with their coordinates (CC0).
"""

from __future__ import annotations

import json
import urllib.parse
from datetime import date, datetime, timedelta

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from ..mirta import simplify_line
from .osm_bares import OVERPASS
from .wikidata import ENDPOINT, HEADERS, point, qid

# ------------------------------------------------------------------------------------------------- OpenStreetMap

SUBSTANCES = {"gas": "gas", "natural_gas": "gas", "oil": "oil", "fuel": "oil", "petroleum": "oil", "crude_oil": "oil"}
PIPE_QUERY = ('[out:json][timeout:600];area["ISO3166-1"="ES"][admin_level=2]->.es;'
              f'way["man_made"="pipeline"]["substance"~"^({"|".join(SUBSTANCES)})$",i](area.es);out tags geom;')
PIPE_FILE = "pipelines.json"
PIPE_TAGS = ("substance", "name", "operator", "usage", "diameter", "pressure", "location")
SIMPLIFY_DEG = 0.0005  # ~50 m, far finer than a 10 km hex


def pipe_kind(substance: str | None) -> str | None:
    """'gas' or 'oil' for an OSM substance value (any case; the first of a `;` list), else None."""
    first = str(substance or "").split(";")[0].strip().lower()
    return SUBSTANCES.get(first)


class OsmTuberias(Source):
    info = SourceInfo(
        id="osm_tuberias",
        title="Gas and oil pipelines in Spain (OpenStreetMap, man_made=pipeline)",
        publisher="OpenStreetMap contributors, via the Overpass API",
        homepage="https://wiki.openstreetmap.org/wiki/Tag:man_made%3Dpipeline",
        license="ODbL 1.0 (© OpenStreetMap contributors)",
        description="Every OpenStreetMap way in Spain tagged man_made=pipeline with a substance of gas, natural_gas, "
        "oil, fuel, petroleum or crude_oil, with its line simplified to about 50 m and its substance, name, operator, "
        "usage, diameter, pressure and location tags. Volunteer-mapped: it mixes transmission with some distribution "
        "and private lines, and it lacks part of the network the operators declare.",
        used_for=["Gas and oil pipelines map layer"],
    )

    def fetch(self, force=False):
        self.download(OVERPASS + urllib.parse.quote(PIPE_QUERY), PIPE_FILE, force=force)

    def process(self):
        raw = json.loads((self.raw_dir / PIPE_FILE).read_text(encoding="utf-8"))
        ways = []
        for e in raw["elements"]:
            geom = e.get("geometry") or []
            tags = e.get("tags", {})
            kind = pipe_kind(tags.get("substance"))
            if e.get("type") != "way" or len(geom) < 2 or kind is None:
                continue
            line = simplify_line([(p["lon"], p["lat"]) for p in geom], SIMPLIFY_DEG)
            ways.append({"osm": e["id"], "kind": kind, "tags": {k: tags[k] for k in PIPE_TAGS if k in tags},
                         "line": [[round(x, 5), round(y, 5)] for x, y in line]})
        ways.sort(key=lambda w: w["osm"])
        return {"vintage": f"OpenStreetMap, {read_manifest(self.id)[PIPE_FILE]['retrieved'][:10]}",
                "_files": [PIPE_FILE], "tags": list(PIPE_TAGS), "ways": ways}


# ------------------------------------------------------------------------------------------------------ ENTSOG

DAY = "2026-12-01"  # the gas day asked for (pinned, like PPM_COMMIT: a refetch takes the same day)
OPERATOR = "ES-TSO-0006"  # Enagás GTS, the Spanish transmission system operator
ENTSOG_API = "https://transparency.entsog.eu/api/v1/operationalData"
CAPACITY_FILE = "firm_technical.json"
KEPT_PREFIXES = ("LNG-", "ITP-")  # LNG entry points and interconnection points; not TVB/PVB, UGS, PRD, FNC


def entsog_citation(day: str) -> str:
    """'ENTSOG TP 01-12-2026 https://transparency.entsog.eu/': the form ENTSOG's terms of use ask for."""
    d = date.fromisoformat(day)
    return f"ENTSOG TP {d.day:02d}-{d.month:02d}-{d.year} https://transparency.entsog.eu/"


OPEN_ENDED_YEAR = 2050  # a periodTo from this year on is ENTSOG's "until further notice" (every such row says 2056)


def last_gas_day(period_to: str | None) -> str | None:
    """The last gas day (06:00 to 06:00, local time) a capacity applies to, from ENTSOG's exclusive periodTo
    ('2026-12-02T06:00:00+01:00' → '2026-12-01'); None for an open-ended or missing one."""
    if not period_to:
        return None
    end = datetime.fromisoformat(period_to)
    if end.year >= OPEN_ENDED_YEAR:
        return None
    return (end - timedelta(hours=6, seconds=1)).date().isoformat()


class EntsogCapacidad(Source):
    info = SourceInfo(
        id="entsog_capacidad",
        title="Firm technical capacity of Spain's LNG terminals and gas interconnection points (ENTSOG Transparency Platform)",
        publisher="ENTSOG, from the data Enagás GTS publishes on the Transparency Platform",
        homepage="https://transparency.entsog.eu/",
        license="ENTSOG Transparency Platform terms of use (download, storage and use allowed; cite «ENTSOG TP "
                "[DD-MM-YYYY] https://transparency.entsog.eu/»; no endorsement implied)",
        description="The firm technical capacity, in kWh a day, that Enagás GTS declares for one gas day at each LNG "
        "entry point and each interconnection point of the Spanish transmission system, with the date it applies "
        "from (and the last gas day it applies to, when it has one). Points that ENTSOG groups in a virtual "
        "interconnection point (VIP Pirineos, VIP Ibérico) have no capacity of their own. A capacity is what the operator offers, not the gas that flows.",
        used_for=["Gas and oil pipelines map layer: LNG terminals and international connections"],
    )

    def url(self) -> str:
        q = {"operatorKey": OPERATOR, "indicator": "Firm Technical", "periodType": "day", "from": DAY, "to": DAY,
             "limit": "-1"}
        return f"{ENTSOG_API}?{urllib.parse.urlencode(q, quote_via=urllib.parse.quote)}"

    def fetch(self, force=False):
        self.download(self.url(), CAPACITY_FILE, force=force)

    def process(self):
        raw = json.loads((self.raw_dir / CAPACITY_FILE).read_text(encoding="utf-8"))
        rows = []
        for r in raw["operationalData"]:
            if not str(r.get("pointKey", "")).startswith(KEPT_PREFIXES) or r.get("value") in (None, ""):
                continue
            if r.get("unit") != "kWh/d":
                raise ValueError(f"entsog_capacidad: {r['pointKey']} in {r.get('unit')!r}, expected kWh/d")
            rows.append({"point": r["pointKey"], "label": r["pointLabel"], "direction": r["directionKey"],
                         "gwh_d": round(float(r["value"]) / 1e6, 1), "since": str(r.get("periodFrom") or "")[:10] or None,
                         "until": last_gas_day(r.get("periodTo"))})
        rows.sort(key=lambda r: (r["point"], r["direction"]))
        return {"vintage": entsog_citation(DAY), "_files": [CAPACITY_FILE], "day": DAY, "operator": OPERATOR,
                "rows": rows}


# ---------------------------------------------------------------------------------------------------- Wikidata

# Instances of LNG terminal (Q15709854) or regasification plant (Q3398676) in Spain, with their position when known.
GNL_QUERY = """
SELECT ?s ?c WHERE {
  VALUES ?k { wd:Q15709854 wd:Q3398676 }
  ?s wdt:P31 ?k; wdt:P17 wd:Q29.
  OPTIONAL { ?s wdt:P625 ?c. }
}"""
GNL_FILE = "terminales_gnl.json"


class WikidataGnl(Source):
    info = SourceInfo(
        id="wikidata_gnl",
        title="Wikidata: LNG terminals in Spain with coordinates",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0 (public domain dedication)",
        description="Every Wikidata item in Spain that is an LNG terminal (Q15709854) or a regasification plant "
        "(Q3398676), with its coordinates. Used for where each terminal stands; volunteer-edited.",
        used_for=["Gas and oil pipelines map layer: where the LNG terminals are"],
    )

    def fetch(self, force=False):
        self.download(ENDPOINT + urllib.parse.quote(" ".join(GNL_QUERY.split())), GNL_FILE, force=force, headers=HEADERS)

    def process(self):
        items: dict[str, dict] = {}
        for b in json.loads((self.raw_dir / GNL_FILE).read_text(encoding="utf-8"))["results"]["bindings"]:
            q = qid(b["s"]["value"])
            lonlat = point(b.get("c", {}).get("value"))
            item = items.setdefault(q, {"qid": q, "lon": None, "lat": None})
            if lonlat and item["lon"] is None:
                item["lon"], item["lat"] = lonlat
        retrieved = read_manifest(self.id)[GNL_FILE]["retrieved"][:10]
        return {"vintage": f"Wikidata, {retrieved}", "_files": [GNL_FILE],
                "terminals": sorted(items.values(), key=lambda t: int(t["qid"][1:]))}

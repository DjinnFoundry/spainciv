"""Escenarios-PNACC 2024: CMIP6 climate projections downscaled to AEMET's ROCIO grid, from the AdapteCCa viewer.

The viewer (https://escenarios.adaptecca.es/, v2.0 of 12 November 2026) serves 30-year climatologies of 11 CMIP6
global models downscaled statistically to 0.05° over the peninsula, the Balearics, Ceuta and Melilla (domain
`spain`) and 0.025° over the Canaries (domain `canarias`): temperature indices by AEMET (method RegBA), precipitation
by IFCA, CSIC-UC (DeepESD-BA), both bias-adjusted to ROCIO. Each layer is one variable of one scenario; its
dimensions pick the period (reference 1971-2000, near_future 2011-2040, medium_future 2041-2070, far_future
2071-2100), the member (a model, or `average`, the ensemble mean), the time filter (a month, a season or the year) and
the domain.

The files come from the viewer's WMS vendor request `REQUEST=Export&FORMAT=netcdf`, listed in its capabilities:
netCDF classic (CDF-1, read by core/netcdf.py), one `(lat, lon)` float32 variable named like the layer, NaN off the
grid, row 0 the southernmost latitude. The documented THREDDS files hold the same data as netCDF-4/HDF5 of 230-540 MB
each, which this stdlib pipeline does not read: they are the fallback if the Export request goes away.

Fetched (members and periods are read from the cached capabilities, never written here):

* the reference (`historical`, period `reference`) and each scenario's three futures, ensemble mean, 12 months and the
  year, for tmean, tasmax, pr, tasminNb0 (days with a minimum below 0 °C) and tasminNa20 (above 20 °C);
* the IPCC AR6 Atlas "simple" hatching of the four map variables (0 = at least 80 % of the models agree on the sign
  of the change, 1 = they do not): it has no member dimension;
* each model's annual value of the four map variables, reference and futures, so the 11-model range of the change is
  computed the same way as the ensemble's;
* AdapteCCa's own anomaly layers for one scenario and period, which `check` compares with spainciv's change.

Each file's global attribute `license` reads "CC-BY 4.0"; AdapteCCa's legal notice allows reuse citing the source and
forbids using its marks.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from urllib.parse import urlencode

from ...core.netcdf import open_nc
from ...core.source import Source, SourceInfo

WMS = "https://escenarios.adaptecca.es/wms"
CAPABILITIES = "capabilities.json"
VARS = ["tmean", "tasmax", "pr", "tasminNb0", "tasminNa20"]
MAP_VARS = ["tmean", "pr", "tasminNb0", "tasminNa20"]  # drawn on the map: hatching and model range
SCENARIOS = ["ssp126", "ssp245", "ssp370", "ssp585"]
PERIODS = {"near_future": "2011-2040", "medium_future": "2041-2070", "far_future": "2071-2100"}
REFERENCE = "reference"
REFERENCE_YEARS = "1971-2000"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
TIME_FILTERS = MONTHS + ["year"]
ENSEMBLE = "average"
HATCH = "_anom_hatching_simple"
# domain → (lon0, lat0, lon1, lat1) and grid spacing (km of latitude)
DOMAINS = {"spain": ((-9.6, 35.1, 4.6, 44.0), 5.56), "canarias": ((-18.3, 27.5, -13.3, 29.5), 2.78)}
# AdapteCCa's own change layers, compared with spainciv's in check(): (variable, its anomaly layer)
CONTROL_SCENARIO, CONTROL_PERIOD, CONTROL_DOMAIN, CONTROL_FILTERS = "ssp245", "medium_future", "spain", ["Jul", "year"]
CONTROL = {"tmean": "tmean_anom", "tasmax": "tasmax_anom", "pr": "pr_relanom", "tasminNb0": "tasminNb0_anom",
           "tasminNa20": "tasminNa20_anom"}
MAGIC = b"CDF\x01"
GRID_TOL = 1e-5  # degrees: a thousandth of the Canaries' 0.025° spacing


@dataclass(frozen=True)
class Request:
    """One Export request: a layer's variable for a scenario, period, member (None for hatching) and time filter."""

    var: str  # the layer's last part, also the netCDF variable's name
    scenario: str  # "historical" for the reference
    period: str
    member: str | None
    time_filter: str
    domain: str

    @property
    def layer(self) -> str:
        return f"cmip6/grid/{self.scenario}/{self.var}"

    @property
    def path(self) -> str:
        """data/raw/adaptecca_cmip6/{domain}/{scenario}/{period}/{var}/{member}_{tf}.nc ("all" for hatching)."""
        return f"{self.domain}/{self.scenario}/{self.period}/{self.var}/{self.member or 'all'}_{self.time_filter}.nc"

    @property
    def url(self) -> str:
        bbox = DOMAINS[self.domain][0]
        q = {"REQUEST": "Export", "SERVICE": "WMS", "VERSION": "1.1.1", "FORMAT": "netcdf", "SRS": "EPSG:4326",
             "DIM_dataset": "cmip6", "DIM_crs": "0", "LAYERS": self.layer, "DIM_scenario": self.scenario,
             "DIM_period": self.period}
        if self.member is not None:
            q["DIM_member"] = self.member
        q |= {"DIM_time_filter": self.time_filter, "DIM_domain": self.domain, "BBOX": ",".join(map(str, bbox))}
        return f"{WMS}?{urlencode(q, safe='/,:')}"


def layer_dims(caps: dict) -> dict[str, dict[str, list[str]]]:
    """{layer name: {dimension: [values]}} of every named layer in the WMS capabilities (JSON form)."""
    out: dict[str, dict[str, list[str]]] = {}
    stack = [caps["Capability"]["Layer"]]
    while stack:
        layer = stack.pop()
        if name := layer.get("Name"):
            out[name] = {e["name"]: e["values"].split(",") for e in layer.get("extents") or []}
        stack.extend(layer.get("layers") or [])
    return out


def models(dims: dict, var: str) -> list[str]:
    """The 11 models of a variable, the same in the reference and every scenario (the capabilities' members less
    `average`)."""
    found = None
    for scenario in ["historical", *SCENARIOS]:
        layer = dims.get(f"cmip6/grid/{scenario}/{var}")
        if layer is None:
            raise ValueError(f"capabilities: no layer cmip6/grid/{scenario}/{var}")
        members = sorted(m for m in layer.get("member", []) if m != ENSEMBLE)
        if ENSEMBLE not in layer.get("member", []):
            raise ValueError(f"capabilities: {scenario}/{var} has no ensemble mean")
        for need, values in (("period", [REFERENCE] if scenario == "historical" else list(PERIODS)),
                             ("time_filter", TIME_FILTERS), ("domain", list(DOMAINS))):
            if missing := set(values) - set(layer.get(need, [])):
                raise ValueError(f"capabilities: {scenario}/{var} lacks {need} {sorted(missing)}")
        if found is not None and members != found:
            raise ValueError(f"capabilities: {scenario}/{var} has other models than the reference")
        found = members
    return found


def requests(caps: dict) -> list[Request]:
    """Every file the source needs, in fetch order."""
    dims = layer_dims(caps)
    for v in MAP_VARS:
        for s in SCENARIOS:
            if f"cmip6/grid/{s}/{v}{HATCH}" not in dims:
                raise ValueError(f"capabilities: no hatching layer for {s}/{v}")
    out = []
    for d in DOMAINS:
        for v in VARS:
            out += [Request(v, "historical", REFERENCE, ENSEMBLE, tf, d) for tf in TIME_FILTERS]
            out += [Request(v, s, p, ENSEMBLE, tf, d) for s in SCENARIOS for p in PERIODS for tf in TIME_FILTERS]
        for v in MAP_VARS:
            out += [Request(v + HATCH, s, p, None, tf, d) for s in SCENARIOS for p in PERIODS for tf in TIME_FILTERS]
        for v in MAP_VARS:
            for m in models(dims, v):
                out.append(Request(v, "historical", REFERENCE, m, "year", d))
                out += [Request(v, s, p, m, "year", d) for s in SCENARIOS for p in PERIODS]
    out += [Request(a, CONTROL_SCENARIO, CONTROL_PERIOD, ENSEMBLE, tf, CONTROL_DOMAIN)
            for a in CONTROL.values() for tf in CONTROL_FILTERS]
    return out


def read_export(raw: bytes, var: str) -> tuple[list[float], list[float], list[float]]:
    """(lon of each point, lat of each point, value of each point; NaN off the grid) of one exported file, points in
    the file's order (row by row from the south). Raises ValueError when it is not the expected netCDF."""
    if raw[:4] != MAGIC:
        raise ValueError(f"not a netCDF classic file (starts {raw[:40]!r})")
    nc = open_nc(raw)
    v = nc.vars.get(var)
    if v is None or v.dims != ("lat", "lon"):
        raise ValueError(f"no (lat, lon) variable {var!r} (has {sorted(nc.vars)})")
    lat, lon = list(nc.read("lat")), list(nc.read("lon"))
    if lat != sorted(lat):
        raise ValueError(f"{var}: latitudes not ascending from the south")
    return [x for _ in lat for x in lon], [y for y in lat for _ in lon], list(nc.read(var))


def same_grid(a: tuple[list[float], list[float]], b: tuple[list[float], list[float]]) -> bool:
    """Two files' (lon, lat) point lists are the same grid. The temperature and the rain files of a domain write the
    same coordinates with different float noise (27.525000000000006 and 27.525 in the Canaries), so they are compared
    to a thousandth of the spacing."""
    return all(len(x) == len(y) and all(abs(p - q) < GRID_TOL for p, q in zip(x, y)) for x, y in zip(a, b))


# Decimals kept in the interim: rain (mm a day) needs four, since a dry summer month of the south-east or the Canaries
# has 0.004 mm a day and two decimals would turn its changes into steps of 25 % or more; °C and days keep two.
DECIMALS = {"pr": 4}


def _r(x: float, var: str = "") -> float | None:
    return None if math.isnan(x) else round(x, DECIMALS.get(var, 2))


class AdapteccaCmip6(Source):
    info = SourceInfo(
        id="adaptecca_cmip6",
        title="Escenarios-PNACC 2024: CMIP6 regional projections (AdapteCCa viewer)",
        publisher="OECC (MITECO), AEMET, IFCA (CSIC-UC); viewer by Predictia",
        homepage="https://escenarios.adaptecca.es/",
        license="CC BY 4.0 (each file's license attribute); AdapteCCa legal notice: reuse citing the source, no use of "
        "its marks",
        description="Climatologies of 11 CMIP6 global models downscaled to 0.05° (0.025° in the Canaries) and "
        "bias-adjusted to AEMET's ROCIO grid: temperature indices by AEMET (RegBA), precipitation by IFCA, CSIC-UC "
        "(DeepESD-BA). For 1971-2000 and for 2011-2040, 2041-2070 and 2071-2100 under SSP1-2.6, SSP2-4.5, SSP3-7.0 and "
        "SSP5-8.5: mean, maximum temperature, precipitation, days with a minimum below 0 °C and above 20 °C, monthly "
        "and annual, the ensemble mean and each model; and the IPCC AR6 Atlas simple hatching of model agreement "
        "(https://doi.org/10.1017/9781009157896.021). Exported as netCDF from the viewer's WMS. Documentation: "
        "https://escenarios.adaptecca.es/doc/datos.pdf.",
        used_for=["Future climate in Climate this month"],
    )

    def capabilities(self, force: bool = False) -> dict:
        path = self.download(f"{WMS}?format=json", CAPABILITIES, force=force)
        return json.loads(path.read_text())

    def fetch(self, force=False):
        reqs = requests(self.capabilities(force))
        print(f"    {len(reqs)} files")
        for r in reqs:
            path = self.download(r.url, r.path, force=force, expect_binary=True)
            try:
                read_export(path.read_bytes(), r.var)
            except ValueError as exc:
                self.discard(r.path)
                raise RuntimeError(f"{r.url}: {exc}") from exc

    def process(self):
        caps = json.loads((self.raw_dir / CAPABILITIES).read_text())
        reqs = requests(caps)
        dims = layer_dims(caps)
        first: dict = {}
        regions: dict = {}
        for domain, (_, spacing) in DOMAINS.items():
            mine = [r for r in reqs if r.domain == domain]
            grids = {}
            coords = None
            for r in mine:
                lon, lat, vals = read_export((self.raw_dir / r.path).read_bytes(), r.var)
                if coords is None:
                    coords = (lon, lat)
                    first[domain] = open_nc((self.raw_dir / r.path).read_bytes()).attrs
                elif not same_grid((lon, lat), coords):
                    raise ValueError(f"{r.path}: another grid than the domain's first file")
                grids[r] = vals
            n = len(coords[0])
            keep = [i for i in range(n) if any(not math.isnan(g[i]) for g in grids.values())]

            def series(var, scenario, period, member=ENSEMBLE):
                rows = [grids[Request(var, scenario, period, member, tf, domain)] for tf in TIME_FILTERS]
                return [[_r(row[i], var) for row in rows] for i in keep]

            def hatch(var, scenario, period):
                rows = [grids[Request(var + HATCH, scenario, period, None, tf, domain)] for tf in TIME_FILTERS]
                return ["".join("." if math.isnan(row[i]) else "1" if row[i] >= 0.5 else "0" for row in rows)
                        for i in keep]

            def year(var, scenario, period, member):
                row = grids[Request(var, scenario, period, member, "year", domain)]
                return [_r(row[i], var) for i in keep]

            region = {
                "lon": [round(coords[0][i], 4) for i in keep], "lat": [round(coords[1][i], 4) for i in keep],
                "spacing_km": spacing,
                "ref": {v: series(v, "historical", REFERENCE) for v in VARS},
                "fut": {s: {p: {v: series(v, s, p) for v in VARS} for p in PERIODS} for s in SCENARIOS},
                "hatch": {s: {p: {v: hatch(v, s, p) for v in MAP_VARS} for p in PERIODS} for s in SCENARIOS},
                "members": {v: {m: {"ref": year(v, "historical", REFERENCE, m),
                                    **{s: {p: year(v, s, p, m) for p in PERIODS} for s in SCENARIOS}}
                                for m in models(dims, v)} for v in MAP_VARS},
            }
            if domain == CONTROL_DOMAIN:
                region["control"] = {}
                for v, a in CONTROL.items():
                    for tf in CONTROL_FILTERS:
                        row = grids[Request(a, CONTROL_SCENARIO, CONTROL_PERIOD, ENSEMBLE, tf, domain)]
                        region["control"][f"{a}_{tf}"] = [_r(row[i]) for i in keep]
            regions[domain] = region
            print(f"    {domain}: {len(keep)} grid points from {len(mine)} files")
        attrs = first["spain"]
        return {
            "vintage": f"Escenarios-PNACC 2024 · visor AdapteCCa {attrs.get('product_version')} "
                       f"({str(attrs.get('date_created'))[:10]})",
            "product_version": attrs.get("product_version"), "date_created": attrs.get("date_created"),
            "license": attrs.get("license"),
            "scenarios": SCENARIOS, "periods": PERIODS, "reference": REFERENCE_YEARS,
            "members": {v: models(dims, v) for v in MAP_VARS}, "time_filters": TIME_FILTERS,
            "regions": regions, "_files": [CAPABILITIES] + [r.path for r in reqs],
        }

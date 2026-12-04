"""cortes.json: the yearly power cuts of each province (TIEPI, in hours, from MITECO's GECOS), by zone and cause, for
the lens «Cortes de luz» (web/js/ext/cortes), the Energy advisor's section and the Unciv blackout
(spain_unciv_cortes.py; DECISIONS A284, E584-E586, F242).

* **Rows**: each province, zone and year has one row, ROW (hours, NIEPI, MVA, supplies) or nothing when the province
  has no such zone that year. A zone is a column of its province's figures, never a place on the map: every hex of a
  province paints its province's figure for the chosen zone.
* **The mean** (E584, a convention of this map): the pseudo-year "mean" is the element-wise mean of the last
  MEAN_YEARS years of the series, so one storm or volcano year does not paint the map on its own. A province missing
  one of those years has no mean.
* **Spain** is GECOS's national file (`national_basis: "source"`), never a mean of the provinces' figures.
* **Communities** (`community_pools`, for the Unciv chance): Σ MVA × hours ÷ Σ MVA over the community's provinces
  (the TIEPI definition pools by installed power), year by year, then the mean of the mean years. The hours are a
  row's function: the Unciv blackout pools the distributor's own faults (`own`, E586). check() holds every year's pool
  of the unplanned and of the own hours to GECOS's published community figures (CAUSE_TOL), so a slip in COMMUNITIES
  or in the pooling shows.
* **Scale** (E584): each zone's colour scale ends at its legal reference in minutes (urban 90 to rural dispersa 540);
  all zones together have no legal reference and end at SCALE_ALL_MIN, a convention of this map.
* **Legal reference** (RD 1955/2000 art. 106.3, as RD 1634/2006 left it): the most unplanned TIEPI a distributor may
  have in a zone of a province in a year, LIMITS. The file pools every distributor of a province, so a pooled figure
  over the limit does not say any one of them broke it; the page says so next to every mention.

check() fails on a land hex whose province has no TOTAL row for the mean, a mean that is not the mean of its years,
Spain's rows that are not the national file's, hours outside [0, MAX_H] or causes that do not add up to TIEPI (within
the source's CAUSE_TOL), a community pool off GECOS's community figure; and gives a NOTE when GECOS offers a year the map does not have.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.lang import tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.miteco_calidad_zonal import CAUSE_TOL, PUBLISHER, ZONES
from ..sources.es.provinces import COMMUNITIES

SOURCE = "miteco_calidad_zonal"
REQUIRES = ["_world", SOURCE]
FILE = "cortes"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
VERSION = 1

MEAN = "mean"  # the pseudo-year of the mean
MEAN_YEARS = 5  # convention (E584): the mean of the series' last five years
# A row: TIEPI and its causes in hours, NIEPI, installed MVA and supplies (None in the years GECOS leaves it empty).
ROW = ("tiepi_h", "programmed_h", "own_h", "force_h", "third_h", "transport_generation_h", "niepi", "mva", "supplies")
CAUSE_COLS = (1, 2, 3, 4, 5)  # the hours of each cause in ROW, which add up to TIEPI
UNPLANNED_COLS = (2, 3, 4, 5)  # the unplanned causes (RD 1955/2000 art. 106.3 counts only these)
OWN_COL = 2  # the distributor's own faults (GECOS «Propias»)
LIMITS = {"U": 1.5, "S": 3.5, "RC": 6, "RD": 9}  # RD 1955/2000 art. 106.3: unplanned TIEPI, hours a year
SCALE_ALL_MIN = 270  # convention (E584): all zones' colour scale tops at 270 minutes; a zone's at its limit × 60
MAX_H = 72.0  # check: no zone's yearly TIEPI above three days (the highest, 46.3 h)
DECIMALS = 3

ZONE_NAMES = {
    "T": tr("Todas las zonas", "All zones"),
    "U": tr("Urbana", "Urban"),
    "S": tr("Semiurbana", "Semi-urban"),
    "RC": tr("Rural concentrada", "Rural clustered"),
    "RD": tr("Rural dispersa", "Rural scattered"),
}
CAUSES = [
    ("programmed", tr("obras programadas", "planned work")),
    ("own", tr("averías de la red", "faults in the network")),
    ("force", tr("fuerza mayor", "force majeure")),
    ("third", tr("terceros", "third parties")),
    ("transport_generation", tr("transporte y generación", "transmission and generation")),
]
NOTE = tr("Minutos que la potencia instalada en media tensión de la provincia pasó sin luz en el año, en cortes de "
          "más de tres minutos, programados o no. No mide casa por casa. Los datos públicos acaban en {last}.",
          "Minutes the province's installed medium-voltage power spent without electricity in the year, in cuts of "
          "more than three minutes, planned or not. It is not measured home by home. The public data end in {last}.")
DESCRIPTION = tr(
    "Tiempo de interrupción equivalente de la potencia instalada (TIEPI) de cada provincia, pasado de horas a minutos "
    "(horas × 60). La Orden ECO/797/2002 lo define como la suma, en cada corte de más de tres minutos, de la potencia "
    "instalada afectada por las horas que duró, dividida entre toda la potencia instalada en media tensión: no es lo "
    "que estuvo sin luz cada casa. Suma los cortes programados y los imprevistos, y junta a todas las distribuidoras "
    "de la provincia. Las zonas son las del Real Decreto 1955/2000, art. 99.4, por los suministros de cada municipio: "
    "urbana (más de 20.000, y las capitales), semiurbana (de 2.000 a 20.000), rural concentrada (de 200 a 2.000) y "
    "rural dispersa (menos de 200). Por defecto el mapa da la media de los cinco últimos años de la serie, una "
    "convención de este mapa para que un año de temporal o de volcán no pinte el mapa solo. Los datos públicos van de "
    "{first} a {last}. Fuente: MITECO, Subdirección General de Energía Eléctrica, GECOS. El MITECO no avala este mapa.",
    "The installed power's equivalent interruption time (TIEPI) of each province, turned from hours into minutes "
    "(hours × 60). Orden ECO/797/2002 defines it as the sum, over every cut longer than three minutes, of the installed "
    "power affected times the hours it lasted, divided by all the installed medium-voltage power: it is not how long "
    "each home went without electricity. It adds planned and unplanned cuts and pools every distributor in the "
    "province. The zones are those of Real Decreto 1955/2000, art. 99.4, by the supplies of each municipality: urban "
    "(over 20,000, and the provincial capitals), semi-urban (2,000 to 20,000), rural clustered (200 to 2,000) and "
    "rural scattered (under 200). By default the map shows the mean of the series' last five years, a convention of "
    "this map so that one storm or volcano year does not paint the map on its own. The public data run from {first} to "
    "{last}. Source: MITECO, Electricity Sub-Directorate, GECOS. MITECO does not endorse this map.")


def row(e: dict) -> list:
    """ROW of one interim zone entry."""
    t = e["tiepi"]
    hours = [e["tiepi_total"], t["p_transport"] + t["p_distribution"], t["i_own"], t["i_force"], t["i_third"],
             t["i_transport"] + t["i_generation"], e["niepi_total"], e["mva"]]
    return [round(x, DECIMALS) for x in hours] + [e["supplies"]]


def mean_row(rows: list[list | None]) -> list | None:
    """The element-wise mean of rows (supplies rounded to a whole number, None if any year lacks them); None when any
    row is missing."""
    if not rows or any(r is None for r in rows):
        return None
    out = [round(sum(r[k] for r in rows) / len(rows), DECIMALS) for k in range(len(ROW) - 1)]
    supplies = [r[-1] for r in rows]
    return out + [None if None in supplies else round(sum(supplies) / len(supplies))]


def unplanned(r: list) -> float:
    return sum(r[k] for k in UNPLANNED_COLS)


def own(r: list) -> float:
    return r[OWN_COL]


def scale_of(zone: str) -> int:
    """The top of a zone's colour scale in minutes: its legal reference, or SCALE_ALL_MIN for all zones."""
    return round(LIMITS[zone] * 60) if zone in LIMITS else SCALE_ALL_MIN


def zones_of(by_year: dict, years: list[int], mean_years: list[int]) -> dict[str, dict[str, list]]:
    """{zone: {period: row}} of one province (or Spain) from its interim {year: {zone: entry}}."""
    out: dict[str, dict[str, list]] = {}
    for z in ZONES:
        per = {str(y): row(by_year[str(y)][z]) for y in years if z in by_year.get(str(y), {})}
        if not per:
            continue
        m = mean_row([per.get(str(y)) for y in mean_years])
        out[z] = ({MEAN: m} if m else {}) | per
    return out


def community_year(data: dict, code: str, year: str, hours=unplanned) -> float | None:
    """A community's `hours` (a row's function) in one year: Σ MVA × hours ÷ Σ MVA over its provinces' TOTAL rows,
    None without any row."""
    rows = [data[p]["T"][year] for p in COMMUNITIES[code][1] if year in data.get(p, {}).get("T", {})]
    return sum(r[7] * hours(r) for r in rows) / sum(r[7] for r in rows) if rows else None


def community_pools(data: dict, mean_years: list[int], hours=unplanned) -> dict[str, float]:
    """{community code: hours}: community_year over mean_years, then their mean. A community with a year of the mean
    without any row has none."""
    out = {}
    for code in COMMUNITIES:
        per_year = [h for y in map(str, mean_years) if (h := community_year(data, code, y, hours)) is not None]
        if len(per_year) == len(mean_years):
            out[code] = sum(per_year) / len(per_year)
    return out


def doc(interim: dict) -> dict:
    years = interim["years"]
    mean_years = years[-MEAN_YEARS:]
    data = {code: zones_of(by_year, years, mean_years) for code, by_year in interim["provinces"].items()}
    return {
        "version": VERSION, "source": SOURCE, "years": years, "national_basis": "source",
        "mean": {"from": mean_years[0], "to": mean_years[-1]},
        "zones": [{"id": z, "name": ZONE_NAMES[z], **({"limit_h": LIMITS[z]} if z in LIMITS else {}),
                   "scale_max_min": scale_of(z)} for z in ZONES],
        "causes": [{"id": k, "name": n} for k, n in CAUSES], "row": list(ROW),
        "data": data, "spain": zones_of(interim["spain"], years, mean_years),
        "offered": interim.get("offered", years),
        "description": DESCRIPTION.format(first=str(years[0]), last=str(years[-1])),
        "note": NOTE.format(last=str(years[-1])), "vintage": f"{PUBLISHER}, {years[0]}-{years[-1]}",
    }


def build() -> None:
    out = doc(load_interim(SOURCE))
    write_web(f"{FILE}.json", out)
    spain = out["spain"]["T"][MEAN][0]
    print(f"    {FILE}.json: {len(out['data'])} provinces, {len(out['years'])} years; Spain {round(spain * 60)} min a "
          f"year ({out['mean']['from']}-{out['mean']['to']} mean)")


# --- check -----------------------------------------------------------------------------------------------------------
def check_doc(d: dict, owner: list[int], states: list[str], interim: dict | None = None) -> list[tuple[str, str]]:
    bad, out = [], []
    mean_years = [str(y) for y in range(d["mean"]["from"], d["mean"]["to"] + 1)]
    if len(mean_years) != MEAN_YEARS or mean_years[-1] != str(d["years"][-1]):
        bad.append(f"the mean runs {d['mean']}, not the last {MEAN_YEARS} years of {d['years']}")
    held = {states[o] for o in owner if o >= 0}
    if missing := sorted(p for p in held if MEAN not in d["data"].get(p, {}).get("T", {})):
        bad.append(f"land provinces without a mean TOTAL row: {missing}")
    for where, zones in [*d["data"].items(), ("Spain", d["spain"])]:
        for z, per in zones.items():
            for period, r in per.items():
                hours = r[:6]
                if any(not 0 <= h <= MAX_H for h in hours):
                    bad.append(f"{where} {z} {period}: hours outside 0-{MAX_H}: {hours}")
                if abs(sum(r[k] for k in CAUSE_COLS) - r[0]) > CAUSE_TOL:
                    bad.append(f"{where} {z} {period}: causes {sum(r[k] for k in CAUSE_COLS):.3f} ≠ TIEPI {r[0]}")
            if MEAN in per and (m := mean_row([per.get(y) for y in mean_years])) != per[MEAN]:
                bad.append(f"{where} {z}: the mean {per[MEAN][:2]}… is not the mean of {mean_years}, {m and m[:2]}…")
    if interim is not None:
        for y, zones in interim["spain"].items():
            for z, e in zones.items():
                if d["spain"].get(z, {}).get(y) != row(e):
                    bad.append(f"Spain {y} {z}: not the national file's row")
        bad += community_problems(d["data"], interim.get("communities"))
    if newer := [y for y in d.get("offered", []) if y > d["years"][-1]]:
        out.append(("NOTE", f"{FILE}.json: GECOS offers {newer}; fetch and process {SOURCE} again"))
    if bad:
        return out + [("FAIL", f"{FILE}.json: {m}") for m in bad[:10]]
    spain = d["spain"]["T"][MEAN][0] * 60
    return out + [("PASS", f"{FILE}.json: {len(d['data'])} provinces, {len(d['years'])} years "
                           f"({d['years'][0]}-{d['years'][-1]}); every land province has its mean; Spain "
                           f"{spain:.0f} min a year ({d['mean']['from']}-{d['mean']['to']}), the national file's"
                           + ("; the community pools match GECOS's" if interim is not None else ""))]


def community_problems(data: dict, published: dict | None) -> list[str]:
    """Each community's yearly pool of its provinces' unplanned and own hours against GECOS's own community figures
    (TOTAL row; within CAUSE_TOL, as each published cell is rounded to 0.01 h), and a community with provinces in the
    file but no figures."""
    if not published:
        return ["the interim has no community figures (process miteco_calidad_zonal again)"]
    bad = []
    for code in COMMUNITIES:
        for y, zones in sorted(published.get(code, {}).items()):
            t = zones["T"]["tiepi"]
            for what, hours, figure in (("unplanned", unplanned, t["i_generation"] + t["i_transport"] + t["i_third"]
                                         + t["i_force"] + t["i_own"]), ("own", own, t["i_own"])):
                got = community_year(data, code, y, hours)
                if got is None or abs(got - figure) > CAUSE_TOL:
                    bad.append(f"{COMMUNITIES[code][0]} {y}: pooled {what} {got} h, GECOS {figure:.2f} h")
        if code not in published and any(p in data for p in COMMUNITIES[code][1]):
            bad.append(f"{COMMUNITIES[code][0]}: no GECOS community figures")
    return bad


def check(web_dir) -> list[tuple[str, str]]:
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_cortes)")]
    world = load_interim("_world")
    return check_doc(json.loads(path.read_text()), world["owner"], world["states"], load_interim(SOURCE))


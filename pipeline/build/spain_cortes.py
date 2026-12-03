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
* **Communities** (`community_pools`, for the Unciv chance): Σ MVA × unplanned TIEPI ÷ Σ MVA over the community's
  provinces (the TIEPI definition pools by installed power), year by year, then the mean of the mean years.
* **Legal reference** (RD 1955/2000 art. 106.3, as RD 1634/2006 left it): the most unplanned TIEPI a distributor may
  have in a zone of a province in a year, LIMITS. The file pools every distributor of a province, so a pooled figure
  over the limit does not say any one of them broke it; the page says so next to every mention.

check() fails on a land hex whose province has no TOTAL row for the mean, a mean that is not the mean of its years,
Spain's rows that are not the national file's, hours outside [0, MAX_H] or causes that do not add up to TIEPI (within
the source's CAUSE_TOL); and gives a NOTE when GECOS offers a year the map does not have.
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
LIMITS = {"U": 1.5, "S": 3.5, "RC": 6, "RD": 9}  # RD 1955/2000 art. 106.3: unplanned TIEPI, hours a year
SCALE_MIN = 540  # the lens's colour scale tops at 9 h (rural dispersa's limit), in minutes (E584)
MAX_H = 72.0  # check: no zone's yearly TIEPI above three days (the highest, 46.3 h)
DECIMALS = 3

ZONE_NAMES = {
    "T": tr("Todas las zonas", "All zones"),
    "U": tr("Urbana", "Urban"),
    "S": tr("Semiurbana", "Semi-urban"),
    "RC": tr("Rural concentrada", "Rural, clustered"),
    "RD": tr("Rural dispersa", "Rural, scattered"),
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
    "{last}. Source: MITECO, Subdirección General de Energía Eléctrica, GECOS. MITECO does not endorse this map.")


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


def community_pools(data: dict, mean_years: list[int]) -> dict[str, float]:
    """{community code: unplanned TIEPI in hours}: each year Σ MVA × unplanned ÷ Σ MVA over its provinces' TOTAL
    rows, then the mean over mean_years. A community with a year of the mean without any row has none."""
    out = {}
    for code, (_, provinces) in COMMUNITIES.items():
        per_year = []
        for y in map(str, mean_years):
            rows = [data[p]["T"][y] for p in provinces if y in data.get(p, {}).get("T", {})]
            if rows:
                per_year.append(sum(r[7] * unplanned(r) for r in rows) / sum(r[7] for r in rows))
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
        "zones": [{"id": z, "name": ZONE_NAMES[z], **({"limit_h": LIMITS[z]} if z in LIMITS else {})} for z in ZONES],
        "causes": [{"id": k, "name": n} for k, n in CAUSES], "row": list(ROW), "scale_max_min": SCALE_MIN,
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
    if newer := [y for y in d.get("offered", []) if y > d["years"][-1]]:
        out.append(("NOTE", f"{FILE}.json: GECOS offers {newer}; fetch and process {SOURCE} again"))
    if bad:
        return out + [("FAIL", f"{FILE}.json: {m}") for m in bad[:10]]
    spain = d["spain"]["T"][MEAN][0] * 60
    return out + [("PASS", f"{FILE}.json: {len(d['data'])} provinces, {len(d['years'])} years "
                           f"({d['years'][0]}-{d['years'][-1]}); every land province has its mean; Spain "
                           f"{spain:.0f} min a year ({d['mean']['from']}-{d['mean']['to']}), the national file's")]


def check(web_dir) -> list[tuple[str, str]]:
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_cortes)")]
    world = load_interim("_world")
    return check_doc(json.loads(path.read_text()), world["owner"], world["states"], load_interim(SOURCE))


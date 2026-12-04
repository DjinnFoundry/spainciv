"""The game tab «Una vida» (web/js/ext/game/vida.js and vidaPanel.js; DECISIONS A355-A357, E665-E667): vida.json and
one numbers file per province, data/vida/<code>.json, which the tab loads when a life is drawn there.

vida.json says what the numbers are (years, ages, scales, the mortality groups), which INE tables they come from and
which province-years had their birth orders filled (sources/es/ine_vida.py). A province's file holds, as integers:

* `mar`: {f, m}: per year from `first_year.mar`, the 47 first-marriage rates per 1,000 of ages 14 («menos de 15») to
  60 («60 y más»), ×100 (INE's two decimals);
* `fer`: {1, 2, 3, 4}: per year from `first_year.fer`, the 35 fertility rates per 1,000 women of ages 15 («15 y
  menos») to 49 («49 y más»), ×100;
* `mort`: {f, m}: per year from `first_year.mort`, the death risk ₙqₓ of each closed group from age 0 per million,
  then the open group's death rate per million (the open group starts at `starts[len - 1]`);
* `ind`: INE's indicators per year from `first_year.ind`, ×100, null where INE has none: e0 {f, m}, mar_age {f, m},
  mar_index {f, m}, icf {1-4, all}, mat_age {1-4, all}, unmarried, sex_ratio.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from ..core.lang import tr
from ..core.store import load_interim_payload, write_web, write_web_folder

REQUIRES = ["ine_vida"]
PRODUCES = ["vida.json"]
COUNTRIES = ("es",)

FILE = "vida.json"
FOLDER = "vida"
RATE_SCALE = 100  # rates ‰ and indicators kept to INE's two decimals
Q_SCALE = 1_000_000  # death risks and the open group's rate, per person
MAX_AGE = 120  # nobody passes it: a game convention (E665)
GZIP_BUDGET = 40_000  # bytes of one province file gzipped
RAW_BUDGET = 5_000_000  # bytes of the whole folder
INDEX_TOLERANCE = 0.007  # INE's two-decimal index plus the rounding of 47 rates to two decimals
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
TABLES = {
    "marriage_rates": (1469, tr("Tasas de primo-nupcialidad por edad, provincia y sexo",
                                "First-marriage rates by age, province and sex")),
    "marriage_index": (1463, tr("Indicador coyuntural de primo-nupcialidad", "Period first-marriage index")),
    "marriage_age": (1464, tr("Edad media al primer matrimonio", "Mean age at first marriage")),
    "fertility_rates": (1466, tr("Tasas de fecundidad por edad y orden de nacimiento",
                                 "Fertility rates by age and birth order")),
    "fertility_index": (1478, tr("Indicador coyuntural de fecundidad por orden de nacimiento",
                                 "Period fertility index by birth order")),
    "maternity_age": (1581, tr("Edad media a la maternidad por orden de nacimiento",
                               "Mean age at maternity by birth order")),
    "unmarried": (1481, tr("Porcentaje de nacimientos de madre no casada", "Share of births to unmarried mothers")),
    "sex_ratio": (1522, tr("Proporción de masculinidad al nacimiento", "Sex ratio at birth")),
    "mortality_1975": (27152, tr("Tablas de mortalidad abreviadas por provincia, 1975-1990",
                                 "Abridged mortality tables by province, 1975-1990")),
    "mortality_1991": (27155, tr("Tablas de mortalidad abreviadas por provincia, desde 1991",
                                 "Abridged mortality tables by province, from 1991")),
}
IND_PARTS = {"e0": ("f", "m"), "mar_age": ("f", "m"), "mar_index": ("f", "m"), "icf": ("1", "2", "3", "4", "all"),
             "mat_age": ("1", "2", "3", "4", "all"), "unmarried": ("all",), "sex_ratio": ("all",)}


def scaled(x: float | None, scale: int) -> int | None:
    return None if x is None else round(x * scale)


def province_doc(p: dict, first: int, last: int) -> dict:
    """A province's numbers file from its interim entry (the module docstring)."""
    years = range(first, last + 1)
    ind = {}
    for key, parts in IND_PARTS.items():
        if key == "e0":
            series = {s: [p["mort"][s][str(y)]["e0"] for y in years] for s in parts}
        else:
            series = {part: [p["ind"][key].get(part, {}).get(str(y)) for y in years] for part in parts}
        series = {part: [scaled(v, RATE_SCALE) for v in vs] for part, vs in series.items()}
        ind[key] = series["all"] if parts == ("all",) else series
    return {
        "mar": {s: [[scaled(v, RATE_SCALE) for v in rates] for _, rates in sorted(by.items(), key=lambda kv: int(kv[0]))]
                for s, by in p["mar"].items()},
        "fer": {k: [[scaled(v, RATE_SCALE) for v in rates] for _, rates in sorted(by.items(), key=lambda kv: int(kv[0]))]
                for k, by in p["fer"].items()},
        "mort": {s: [[scaled(q, Q_SCALE // 1000) for q in t["q"]] + [scaled(t["m"], Q_SCALE // 1000)]
                     for _, t in sorted(by.items(), key=lambda kv: int(kv[0]))]
                 for s, by in p["mort"].items()},
        "ind": ind,
    }


def make(payload: dict) -> tuple[dict, dict[str, dict]]:
    """(vida.json, {province code: numbers file}) from the ine_vida interim payload."""
    data = payload["data"]
    first, last = data["first"], data["last"]
    files = {code: province_doc(p, first, last) for code, p in sorted(data["provinces"].items())}
    doc = {
        "version": 1,
        "source": "ine_vida",
        "vintage": tr(f"INE, Indicadores Demográficos Básicos y Tablas de mortalidad por provincia, {first}-{last}",
                      f"INE, Basic Demographic Indicators and provincial mortality tables, {first}-{last}"),
        "first": first,
        "last": last,
        "first_year": {**data["first_year"], "ind": first},
        "ages": {"mar": [14, 60], "fer": [15, 49]},
        "starts": data["starts"],
        "max_age": MAX_AGE,
        "scale": {"rate": RATE_SCALE, "q": Q_SCALE},
        "tables": {key: {"id": tid, "url": TABLE_URL.format(id=tid), "title": title} for key, (tid, title) in TABLES.items()},
        "provinces": sorted(files),
        "filled": {code: years for code, years in sorted(data["filled"].items())},
        "folder": FOLDER,
    }
    return doc, files


def build() -> None:
    doc, files = make(load_interim_payload("ine_vida"))
    write_web(FILE, doc)
    write_web_folder(FOLDER, files)
    sizes = [len(json.dumps(f, separators=(",", ":"))) for f in files.values()]
    print(f"    {len(files)} province files, {sum(sizes) / 1e6:.1f} MB, years {doc['first']}-{doc['last']}, "
          f"{sum(len(v) for v in doc['filled'].values())} province-years with birth orders filled")


# --- check -------------------------------------------------------------------------------------------------------------

def index_problems(code: str, f: dict, doc: dict) -> list[str]:
    """The age rates of a province file that no longer add up to INE's indexes (Σ ‰ / 1000)."""
    out = []
    fy = doc["first_year"]
    for s in ("f", "m"):
        for k, rates in enumerate(f["mar"][s]):
            y = fy["mar"] + k
            idx = f["ind"]["mar_index"][s][y - fy["ind"]]
            if idx is not None and abs(sum(rates) / RATE_SCALE / 1000 - idx / RATE_SCALE) > INDEX_TOLERANCE:
                out.append(f"{code} marriage {s} {y}")
    filled = set(doc["filled"].get(code, []))
    for order in ("1", "2", "3", "4"):
        for k, rates in enumerate(f["fer"][order]):
            y = fy["fer"] + k
            idx = f["ind"]["icf"][order][y - fy["ind"]]
            if y not in filled and idx is not None and abs(sum(rates) / RATE_SCALE / 1000 - idx / RATE_SCALE) > INDEX_TOLERANCE:
                out.append(f"{code} fertility order {order} {y}")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """vida.json and its province files: one per province, none extra, every year from the first to `last`, the age
    rates adding up to INE's indexes, each file within GZIP_BUDGET gzipped and the folder within RAW_BUDGET."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the game's «Una vida» tab is off)")] if is_es else []
    doc = json.loads(path.read_text(encoding="utf-8"))
    folder = web_dir / doc["folder"]
    have = {p.stem for p in folder.glob("*.json")}
    want = set(doc["provinces"])
    out = []
    if have != want:
        out.append(("FAIL", f"{FILE}: province files missing {sorted(want - have)}, extra {sorted(have - want)}"))
    last, fy, n_q = doc["last"], doc["first_year"], len(doc["starts"])
    raw = big = 0
    problems: list[str] = []
    for code in sorted(want & have):
        text = (folder / f"{code}.json").read_bytes()
        raw += len(text)
        if len(gzip.compress(text)) > GZIP_BUDGET:
            big += 1
        f = json.loads(text)
        lengths = {"mar": last - fy["mar"] + 1, "fer": last - fy["fer"] + 1, "mort": last - fy["mort"] + 1}
        for key, n in lengths.items():
            if any(len(series) != n for series in f[key].values()):
                problems.append(f"{code} {key}: not one row per year {fy[key]}-{last}")
        if any(not (2 <= len(row) <= n_q) for rows in f["mort"].values() for row in rows):
            problems.append(f"{code} mort: a year with more groups than {doc['starts']}")
        problems += index_problems(code, f, doc)
    if problems:
        out.append(("FAIL", f"{FILE}: {len(problems)} problems, first {problems[:3]}"))
    if big:
        out.append(("FAIL", f"{FILE}: {big} province files over {GZIP_BUDGET // 1000} kB gzipped"))
    if raw > RAW_BUDGET:
        out.append(("FAIL", f"{FILE}: the province files take {raw / 1e6:.1f} MB, over {RAW_BUDGET / 1e6:.0f} MB"))
    filled = sum(len(v) for v in doc["filled"].values())
    out.append(("NOTE", f"{FILE}: {filled} province-years with birth orders filled from Spain's shares (E666)"))
    if not any(level == "FAIL" for level, _ in out):
        out.append(("PASS", f"{FILE}: {len(want)} provinces, {doc['first']}-{last}, {raw / 1e6:.1f} MB"))
    return out

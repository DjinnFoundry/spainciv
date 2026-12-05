"""partida.json: what «Tres ciudades» / "Three cities" reads for every land hex of Spain, the game tab of the daily game
(web/js/ext/game/partida.js; DECISIONS A130-A134, E373-E382, F146, F147).

* **Yields** (E374): the definitions of nation.json. Food = CNAE section A, Production = B + C + F, Culture = R, all
  employed residents counted where they live (INE Annual Population Census, 1 January 2024); Science = (J + M) × the
  community's R&D personnel per J + M worker (spain.rd_rates, INE R&D statistic 2025), null in Ceuta and Melilla
  (statistical secrecy). Each municipality's sections go to its hexes in the share each hex holds of it
  (spain.population_weights: the area-proportional split of every municipal lens), and the integers are rounded by the
  largest remainder, so that Food, Production and Culture add up exactly to nation.json and Science to the rounded sum
  of the communities.
* **«estimado»** (E375): INE gives the sections only for municipalities of 500 residents or more (table 69992 and
  69962). For each province and section, the remainder (province minus its detailed municipalities) is shared among
  its other municipalities by each one's employed residents (table 66594, the same census date); those INE leaves blank
  first get a slice of what is left (the province's remainder of employed minus the known small ones) by their Padrón
  2024 residents. `modelled` holds the part of each hex's yield that comes from this split.
* **Residents per year** (E376): the same shares times each municipality's Padrón figure of 1 January of the year,
  after fill_year (a municipality that absorbed others adds up their figures; one split from a parent takes the
  parent's figure by area share). 2025 is habitantes.json, not repeated here.
* **Oficios** (E659, E660): employed residents by CNO-11 major group (INE census, 1 January 2024, tables 69991 and
  69959), folded into five trades (OFICIOS), shared among the hexes like the yields and rounded so that each trade adds
  up exactly to Spain's figure. Municipalities under 500 residents take a share of their province's remainder by the
  same E375 method (`modelled`). «No consta» is left out: the shares are of the workers with a stated occupation.
* **Gold** (E381): the GDP of each province (INE Regional Accounts) ÷ its Padrón residents on 1 January of the same
  year, euros, every year of the ten that has both (2025 only for the single-province communities, the ones INE's
  advance estimate covers), with INE's estimate stage of each year. Provincial context, never split per hex.
* **id** (A131): six base-36 characters of a sha256 over every input the game's model reads, so a game code made on
  other data is recognised: this file, habitantes.json, the patrimonio lenses, wonders.json, nation.json's yields and
  world.json's grid, owner, water and rivers (the last two for the entorno, E504, worked out in the browser; A204).
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from ..core.hexgrid import land_cells
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, read_web, write_web
from ..countries import active
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_OF
from . import spain_habitantes
from .spain import population_weights, rd_rates
from .spain_novedades import STAGES
from .texts_es import vintage

REQUIRES = ["_world", "siane", "ine_padron", "ine_censo_ocupados", "ine_censo_actividad", "ine_imasd", "ine_pib",
            "ine_alteraciones", "ine_censo_ocupaciones", "lenses.json", "habitantes.json", "wonders.json", "nation.json", "world.json"]
FILE = "partida.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
FIRST_YEAR, LAST_YEAR = 2016, 2025  # the ten turns: the Padrón of 1 January 2016 … 2025
SOURCES = ["ine_padron", "ine_alteraciones", "ine_censo_ocupados", "ine_censo_actividad", "ine_imasd", "ine_pib",
           "ine_censo_ocupaciones"]
SECTIONS = ("A", "B", "C", "F", "J", "M", "R")
YIELD_SECTIONS = {"food": ("A",), "production": ("B", "C", "F"), "culture": ("R",)}
# The trades of «Tres ciudades» (E659): CNO-11 major groups, in the order the game shows them. Group 0 (armed forces)
# is in neither INE table; «No consta» (nc) is in no trade.
OFICIOS = {"tec": ("2", "3"), "art": ("7", "8"), "campo": ("6",), "serv": ("5",), "otros": ("1", "4", "9")}
OCCUPATIONS = tuple(g for groups in OFICIOS.values() for g in groups)
PATRIMONIO = ("heritage", "museums", "castles", "fiestas")  # the lenses whose counts make a hex's patrimonio (E377)
NO_RD = ("18", "19")  # Ceuta and Melilla: INE keeps their R&D personnel secret
ABSORBED = ("absorbed", "merged")

NOTES = {
    "estimado": tr("INE no publica el empleo por sector de los municipios de menos de 500 habitantes. Lo que falta en "
                   "cada provincia se reparte entre ellos según sus ocupados del mismo censo; esa parte es un "
                   "«estimado».",
                   "INE does not publish employment by sector for municipalities of fewer than 500 residents. What is "
                   "missing in each province is shared among them by their employed residents in the same census; "
                   "that part is an «estimate»."),
    "science": tr("Ciencia es el personal en I+D de la comunidad, en equivalencia a jornada completa (EJC), repartido "
                  "entre sus hexágonos por los ocupados en información y comunicaciones y en actividades profesionales, "
                  "científicas y técnicas; ningún hexágono tiene una cifra propia. Ceuta y Melilla no tienen dato.",
                  "Science is the community's R&D personnel in full-time equivalent (FTE), shared among its hexes by the "
                  "residents employed in information and communication and in professional, scientific and technical "
                  "activities; no hex has a figure of its own. Ceuta and Melilla have no figure."),
    "census": tr("Comida, Producción, Ciencia, Cultura y los oficios no cambian en los diez turnos, porque el INE no da el "
                 "empleo por sector u ocupación ni la I+D año a año por municipio; solo los habitantes cambian de año en "
                 "año.",
                 "Food, Production, Science, Culture and the trades stay the same in all ten turns, because INE does not "
                 "publish employment by sector or occupation or R&D year by year per municipality; only the residents "
                 "change from year to year."),
    "oficios": tr("Los oficios son los ocupados del censo de 2024 por gran grupo de la Clasificación Nacional de "
                  "Ocupaciones, contados donde viven: profesionales y técnicos (grupos 2 y 3), artesanos y operarios (7 "
                  "y 8), campo y pesca (6, los trabajadores cualificados; los peones del campo están en el 9, con las "
                  "ocupaciones elementales), servicios y ventas (5) y dirección, oficina y ocupaciones elementales (1, 4 "
                  "y 9). Los que el censo deja sin ocupación («No consta») no cuentan en los porcentajes. El INE no da "
                  "la ocupación de los municipios de menos de 500 habitantes: lo que falta en cada provincia se reparte "
                  "entre ellos según sus ocupados, y esa parte es un «estimado».",
                  "The trades are the employed residents of the 2024 census by major group of the Spanish classification "
                  "of occupations (CNO-11), counted where they live: professionals and technicians (groups 2 and 3), "
                  "craft and machine workers (7 and 8), farm, forest and fishing workers (6, the skilled ones; farm "
                  "labourers are in 9, with the elementary occupations), services and sales (5) and managers, office "
                  "and elementary jobs (1, 4 and 9). Those the census leaves without an occupation («No consta») do not "
                  "count in the shares. INE does not publish occupations for municipalities of fewer than 500 "
                  "residents: what is missing in each province is shared among them by their employed residents, and "
                  "that part is an «estimate»."),
    "gold": tr("El oro es el PIB por habitante de la provincia (Contabilidad Regional del INE ÷ Padrón), contexto "
               "provincial que no se reparte por hexágonos ni suma puntos.",
               "Gold is the province's GDP per inhabitant (INE Regional Accounts ÷ Padrón), provincial context that "
               "is not split among hexes and scores no points."),
}


# --- the modelled remainder ----------------------------------------------------------------------------------------

def remainder_sections(province: dict, detailed: dict[str, dict], small: list[str], employed: dict[str, int | None],
                       residents: dict[str, int | None], keys: tuple = SECTIONS) -> dict[str, dict[str, float]]:
    """The sections of the municipalities INE does not detail, in one province (E375).

    province: the province's {total, A, B, …}; detailed: {code: sections} of its detailed municipalities; small: its
    other municipalities; employed: each small one's employed residents (table 66594) or None where INE leaves it
    blank; residents: Padrón residents of the census year, to share what is left among the blank ones; keys: the
    breakdown to share (CNAE sections, or OCCUPATIONS for the trades). Returns {code: {key: float}} for the small ones,
    adding up to the province's remainder of each key."""
    if not small:
        return {}
    rem = {s: province.get(s, 0) - sum(v.get(s, 0) for v in detailed.values()) for s in keys}
    rem_total = province["total"] - sum(v["total"] for v in detailed.values())
    known = sum(e for e in employed.values() if e)
    left = max(rem_total - known, 0)
    blank = [g for g in small if not employed.get(g)]
    blank_res = sum(residents.get(g) or 0 for g in blank)
    weight = {g: employed[g] if employed.get(g) else (left * (residents.get(g) or 0) / blank_res if blank_res else 0)
              for g in small}
    whole = sum(weight.values())
    return {g: {s: rem[s] * weight[g] / whole if whole else 0.0 for s in keys} for g in small}


def municipal_sections(world: dict, occ: dict, act: dict, padron: dict, census_year: int,
                       keys: tuple = SECTIONS) -> tuple[dict, set]:
    """({code: {key: people}} for every municipality of the map, detailed or modelled; the codes that are modelled).
    occ is a CensoEmpleo interim: ine_censo_ocupados with SECTIONS, ine_censo_ocupaciones with OCCUPATIONS."""
    det = occ["municipalities"]
    muni = padron["municipalities"]
    small: dict[str, list[str]] = {}
    for g in world["counties"]:
        if g not in det:
            small.setdefault(g[:2], []).append(g)
    out = {g: {s: float(v.get(s, 0)) for s in keys} for g, v in det.items()}
    modelled: set[str] = set()
    for prov, codes in sorted(small.items()):
        detailed = {g: v for g, v in det.items() if g[:2] == prov}
        employed = {g: (act["municipalities"].get(g) or {}).get("employed") for g in codes}
        residents = {g: muni.get(g, {}).get("pop", {}).get(str(census_year)) for g in codes}
        part = remainder_sections(occ["provinces"][prov], detailed, codes, employed, residents, keys)
        out |= part
        modelled |= set(part)
    return out, modelled


# --- residents per year --------------------------------------------------------------------------------------------

def fill_year(code: str, year: int, pop: dict[str, dict], events: list[dict], hits: dict[str, int]) -> float | None:
    """A municipality's Padrón residents on 1 January of `year`, filling a gap (E376): when it has no figure, the sum of
    the municipalities it absorbed that have one; failing that, when it split from a parent, the parent's figure shared
    among the parent and its children with no figure that year by area share (`hits`: the map's samples on each, so a
    child too small to be sampled gets 0). None when nothing gives it."""
    y = str(year)
    own = pop.get(code, {}).get(y)
    if own is not None:
        return own
    absorbed = [e["code"] for e in events if e["kind"] in ABSORBED and code in e.get("into", [])]
    parts = [pop[g][y] for g in absorbed if pop.get(g, {}).get(y) is not None]
    if parts:
        return sum(parts)
    for e in events:
        if e["kind"] != "split" or e["code"] != code:
            continue
        for parent in e.get("from", []):
            whole = pop.get(parent, {}).get(y)
            if whole is None:
                continue
            group = [parent] + sorted({x["code"] for x in events if x["kind"] == "split" and parent in x.get("from", [])
                                       and pop.get(x["code"], {}).get(y) is None})
            area = sum(hits.get(g, 0) for g in group)
            return whole * hits.get(code, 0) / area if area else None
    return None


def parent_share(code: str, year: int, pop: dict[str, dict], events: list[dict], hits: dict[str, int]) -> float | None:
    """A parent's own residents in a year when some of its children had no figure yet: the parent's figure times its
    area share of the group (the counterpart of fill_year's split rule), else its own figure."""
    y = str(year)
    own = pop.get(code, {}).get(y)
    if own is None:
        return fill_year(code, year, pop, events, hits)
    kids = sorted({e["code"] for e in events if e["kind"] == "split" and code in e.get("from", [])
                   and pop.get(e["code"], {}).get(y) is None and e["code"] in hits})
    if not kids:
        return own
    area = sum(hits.get(g, 0) for g in [code, *kids])
    return own * hits.get(code, 0) / area if area else own


def largest_remainder(values: list[float], target: int) -> list[int]:
    """Whole numbers that add up to `target`, each the floor of its value plus one for the largest remainders (ties to
    the lower index). The values must add up to within one unit per value of target."""
    floors = [int(v // 1) for v in values]
    need = target - sum(floors)
    order = sorted(range(len(values)), key=lambda k: (-(values[k] - floors[k]), k))
    if not 0 <= need <= len(values):
        raise ValueError(f"largest_remainder: cannot reach {target} from {sum(values):.2f}")
    for k in order[:need]:
        floors[k] += 1
    return floors


# --- the per-hex figures -------------------------------------------------------------------------------------------

def hex_shares(weights: list, pops: list) -> list[list[tuple[int, float]]]:
    """Each cell's [(municipality index, share of the municipality)], from spain.population_weights."""
    return [[(k, ppl / pops[k]) for k, ppl in parts if pops[k]] for parts in weights]


def hex_yields(cells: list[int], shares: list, counties: list[str], sections: dict, modelled_codes: set,
               rates: dict) -> tuple[dict, dict]:
    """({yield: [float per land cell]}, {yield: [float per land cell]} of the modelled part)."""
    keys = ("food", "production", "science", "culture")
    vals = {k: [0.0] * len(cells) for k in keys}
    est = {k: [0.0] * len(cells) for k in keys}
    for n, cell in enumerate(cells):
        for k, share in shares[cell]:
            g = counties[k]
            sec = sections.get(g)
            if not sec:
                continue
            got = {y: sum(sec[s] for s in ss) * share for y, ss in YIELD_SECTIONS.items()}
            rate = rates.get(COMMUNITY_OF[g[:2]])
            got["science"] = (sec["J"] + sec["M"]) * share * rate if rate else 0.0
            for y, v in got.items():
                vals[y][n] += v
                if g in modelled_codes:
                    est[y][n] += v
    return vals, est


def hex_oficios(cells: list[int], shares: list, counties: list[str], groups: dict, modelled_codes: set,
               nation: dict) -> dict:
    """{trade: [int per land cell], "modelled": [int per land cell]} (E659, E660): each trade's people shared like the
    yields and rounded to Spain's figure (nation: ine_censo_ocupaciones' {group: people}); modelled is the part of the
    stated total (the five trades together) that comes from the municipalities INE does not detail."""
    vals = {t: [0.0] * len(cells) for t in OFICIOS}
    est = [0.0] * len(cells)
    for n, cell in enumerate(cells):
        for k, share in shares[cell]:
            g = counties[k]
            occ = groups.get(g)
            if not occ:
                continue
            for t, gs in OFICIOS.items():
                v = sum(occ[x] for x in gs) * share
                vals[t][n] += v
                if g in modelled_codes:
                    est[n] += v
    out = {t: largest_remainder(v, sum(nation.get(x, 0) for x in OFICIOS[t])) for t, v in vals.items()}
    stated = [sum(out[t][n] for t in OFICIOS) for n in range(len(cells))]
    out["modelled"] = [min(s, round(m)) for s, m in zip(stated, est)]
    return out


def hex_pop(cells: list[int], shares: list, counties: list[str], year: int, pop: dict, events: list, hits: dict) -> list[int]:
    """Residents of each land cell on 1 January of `year`, rounded as spain_habitantes.doc does."""
    figure = {}
    for k, g in enumerate(counties):
        v = parent_share(g, year, pop, events, hits)
        figure[k] = v or 0
    return [round(sum(figure[k] * share for k, share in shares[c])) for c in cells]


def gdp_per_head(pib: dict, padron: dict, years: list[int]) -> dict[str, dict[str, int]]:
    """{province: {year: GDP ÷ Padrón residents on 1 January of that year}}, euros, for the years with both."""
    out = {}
    for fips, series in sorted(pib["series"].items()):
        people = padron["provinces"].get(fips, {}).get("pop", {})
        row = {str(y): round(series[str(y)] / people[str(y)]) for y in years
               if series.get(str(y)) is not None and people.get(str(y))}
        if row:
            out[fips] = row
    return out


def gdp_stages(pib: dict, years: list[int]) -> dict:
    """{year: INE's estimate stage, as each language says it} for the years whose stage INE gives."""
    status = pib.get("status") or {}
    return {str(y): STAGES[status[str(y)]] for y in years if status.get(str(y)) in STAGES}


def rd_sum(rd: dict) -> int:
    """The communities' R&D personnel added up and rounded: what the hexes' Science adds up to (Ceuta and Melilla,
    secret, are not in it; INE's national total is a little more)."""
    return round(sum((rd["communities"].get(c) or {}).get("personnel_fte") or 0 for c in COMMUNITIES))


def id_file(doc_: dict, owner: list[int], keys: tuple[str, ...]) -> dict:
    """The file's part of a model id: its `keys`, "cells" being the land hexes its rows follow (A467). The file stopped
    listing them; the id keeps them, so a model has the id it had before."""
    return {k: land_cells(owner) if k == "cells" else doc_[k] for k in keys}


def model_id(doc_: dict, people: list, lenses: dict, wonders: list, world: dict, nation_yields: dict) -> str:
    """Six base-36 characters of a sha256 over every input the game's model reads (A131)."""
    body = {
        "file": id_file(doc_, world["owner"], ("years", "cells", "yields", "modelled", "pop", "spain_pop", "gdp_pc", "oficios")),
        "people": people,
        "lenses": [lenses[k] for k in PATRIMONIO],
        "wonders": [[w.get("cell"), w.get("cells"), w.get("rule")] for w in wonders],
        "world": [world["owner"], world["grid"], world["water"], world["rivers"]],
        "nation": nation_yields,
    }
    return short_id(body)


def short_id(body) -> str:
    """Six base-36 characters of a sha256 over `body` as sorted, compact JSON (A131)."""
    n = int(hashlib.sha256(json.dumps(body, separators=(",", ":"), sort_keys=True).encode()).hexdigest(), 16)
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    for _ in range(6):
        n, r = divmod(n, 36)
        out += digits[r]
    return out


def model_inputs(web: Path) -> tuple[list, dict, list, dict, dict]:
    """(habitantes.people, {lens: values}, wonders, world (grid, owner, water, rivers), nation yields) as the web data
    has them."""
    read = lambda n: read_web(web, n)
    lenses = {l["id"]: l["values"] for l in read("lenses.json")["lenses"] if l["id"] in PATRIMONIO}
    world = read("world.json")
    return (read(f"{spain_habitantes.FILE}.json")["people"], lenses, read("wonders.json")["wonders"],
            {k: world[k] for k in ("owner", "grid", "water", "rivers")}, read("nation.json")["nation"]["yields"])


def doc(world: dict, weights: list, pops: list, sections: dict, modelled_codes: set, rates: dict, padron: dict,
        events: list, pib: dict, nation_yields: dict, years: list[int], census_year: int, rd_year: int,
        vintages: dict, rd_total: int, oficios: tuple[dict, set, dict, int]) -> dict:
    """The file without its id. oficios: ({code: occupation groups}, the modelled codes, Spain's groups, the year)."""
    owner, counties = world["owner"], world["counties"]
    cells = land_cells(owner)  # the file's rows, which it leaves out (A467)
    owner_fips = [world["states"][o] if o >= 0 else None for o in owner]
    shares = hex_shares(weights, pops)
    vals, est = hex_yields(cells, shares, counties, sections, modelled_codes, rates)
    no_rd = [n for n, c in enumerate(cells) if COMMUNITY_OF[owner_fips[c]] in NO_RD]
    yields, modelled = {}, {}
    for key, v in vals.items():
        target = round(sum(v)) if key == "science" else nation_yields[key]
        yields[key] = largest_remainder(v, target)
        modelled[key] = [min(y, round(m)) for y, m in zip(yields[key], est[key])]
    if sum(yields["science"]) != rd_total:
        raise ValueError(f"science adds up to {sum(yields['science'])}, the communities to {rd_total}")
    for n in no_rd:
        yields["science"][n] = None
    hits = Counter(k for s in world["county_samples"] for k in s if k >= 0)
    hits_by_code = {counties[k]: h for k, h in hits.items()}
    muni = padron["municipalities"]
    pop_years = {str(y): hex_pop(cells, shares, counties, y, {g: m.get("pop", {}) for g, m in muni.items()}, events,
                                 hits_by_code) for y in years[:-1]}
    return {
        "version": VERSION, "sources": SOURCES, "vintage": vintages,
        "years": years, "census_year": census_year, "rd_year": rd_year,
        "yields": yields, "modelled": modelled, "pop": pop_years,
        "spain_pop": {str(y): padron["nation"][str(y)] for y in years},
        "gdp_pc": gdp_per_head(pib, padron, years),
        "gdp_stage": gdp_stages(pib, years),
        "oficios": hex_oficios(cells, shares, counties, oficios[0], oficios[1], oficios[2]),
        "oficios_year": oficios[3],
        "notes": NOTES,
    }


# --- checks --------------------------------------------------------------------------------------------------------

def problems(doc_: dict, owner: list[int], nation_yields: dict, rd_total: int | None, people: list,
             trades: dict | None = None) -> list[str]:
    """What is wrong with a partida.json against the grid, nation.json's yields, the communities' R&D personnel
    (rd_total; None leaves Science's total unchecked), habitantes.json and Spain's people in each trade (trades: {trade:
    people}; None leaves the trades' totals unchecked). Empty when nothing is."""
    out = []
    cells = land_cells(owner)  # the file's rows (A467)
    n = len(cells)
    years = doc_.get("years") or []
    if years != list(range(FIRST_YEAR, LAST_YEAR + 1)):
        out.append(f"years must run {FIRST_YEAR}-{LAST_YEAR}")
    for key in ("food", "production", "science", "culture"):
        y, m = doc_.get("yields", {}).get(key), doc_.get("modelled", {}).get(key)
        if not isinstance(y, list) or len(y) != n or not isinstance(m, list) or len(m) != n:
            out.append(f"{key}: one value per land cell")
            continue
        got = sum(v for v in y if v)
        want = rd_total if key == "science" else nation_yields[key]
        if want is not None and got != want:
            out.append(f"{key} adds up to {got:,}, not {want:,}")
        if any(v is None and key != "science" or v is not None and v < 0 for v in y):
            out.append(f"{key}: a value that is null or below zero")
        if bad := [k for k, (a, b) in enumerate(zip(y, m)) if b < 0 or b > (a or 0)]:
            out.append(f"{key}: modelled above the yield at {len(bad)} cells ({bad[:5]})")
    spain_pop = doc_.get("spain_pop", {})
    for y in years:
        row = doc_.get("pop", {}).get(str(y)) if y < LAST_YEAR else [people[c] for c in cells]
        if str(y) in doc_.get("pop", {}) and y == LAST_YEAR:
            out.append(f"{LAST_YEAR} is habitantes.json's and must not be repeated")
        if not isinstance(row, list) or len(row) != n or any(not isinstance(v, int) or v < 0 for v in row):
            out.append(f"pop {y}: one whole number ≥ 0 per land cell")
            continue
        total_ = sum(row)
        ref = spain_pop.get(str(y))
        if not ref or abs(total_ - ref) > spain_habitantes.TOLERANCE * ref:
            out.append(f"pop {y}: the hexes add up to {total_:,}, the Padrón to {ref}")
    if not doc_.get("gdp_pc"):
        out.append("gdp_pc is empty")
    out += oficios_problems(doc_.get("oficios") or {}, n, trades)
    return out


def oficios_problems(of: dict, n: int, trades: dict | None) -> list[str]:
    out = []
    for t in (*OFICIOS, "modelled"):
        v = of.get(t)
        if not isinstance(v, list) or len(v) != n or any(not isinstance(x, int) or x < 0 for x in v):
            out.append(f"oficios {t}: one whole number ≥ 0 per land cell")
            return out
    if trades is not None:
        for t in OFICIOS:
            if sum(of[t]) != trades[t]:
                out.append(f"oficios {t} adds up to {sum(of[t]):,}, not {trades[t]:,}")
    if bad := [k for k in range(n) if of["modelled"][k] > sum(of[t][k] for t in OFICIOS)]:
        out.append(f"oficios: modelled above the stated total at {len(bad)} cells ({bad[:5]})")
    return out


def spain_trades(nation: dict) -> dict:
    """{trade: Spain's people in it} from ine_censo_ocupaciones' national {group: people}."""
    return {t: sum(nation.get(g, 0) for g in gs) for t, gs in OFICIOS.items()}


def check(web_dir) -> list[tuple[str, str]]:
    """partida.json, on a map that has it: lengths, exact yield totals, residents per year within
    spain_habitantes.TOLERANCE of the Padrón, modelled ≤ yield, the trades (one whole number per land cell in each, each
    adding up to Spain's census, modelled ≤ the stated total) and the id recomputed from the inputs."""
    web = Path(web_dir)
    path = web / FILE
    if not path.exists():
        return []
    doc_ = json.loads(path.read_text())
    people, lenses, wonders, world, nation_yields = model_inputs(web)
    try:
        rd_total = rd_sum(load_interim("ine_imasd"))
    except FileNotFoundError:
        rd_total = None  # a site checked without the interims: the other totals still are
    try:
        trades = spain_trades(load_interim("ine_censo_ocupaciones")["nation"])
    except FileNotFoundError:
        trades = None
    bad = problems(doc_, world["owner"], nation_yields, rd_total, people, trades)
    want = model_id(doc_, people, lenses, wonders, world, nation_yields)
    if doc_.get("id") != want:
        bad.append(f"id {doc_.get('id')} is not the one its inputs give ({want})")
    if bad:
        return [("FAIL", f"{FILE}: {m}") for m in bad]
    n = len(land_cells(world["owner"]))
    est = sum(1 for k in range(n) if any(doc_["modelled"][y][k] for y in doc_["modelled"]))
    return [("PASS", f"{FILE}: {n} land hexes, yields add up to nation.json, {est} with an estimated "
                     f"share, trades add up to the census, residents {doc_['years'][0]}-{doc_['years'][-1]} within the Padrón's, id {doc_['id']}")]


def build() -> None:
    world = load_interim("_world")
    lau = load_interim("siane")
    padron_p = load_interim_payload("ine_padron")
    padron = padron_p["data"]
    occ_p = load_interim_payload("ine_censo_ocupados")
    occ = occ_p["data"]
    act = load_interim("ine_censo_actividad")
    rd_p = load_interim_payload("ine_imasd")
    rd = rd_p["data"]
    pib_p = load_interim_payload("ine_pib")
    events = load_interim("ine_alteraciones")["events"]
    proj = active().world_projection(world)
    pops, _, weights, _ = population_weights(world, proj, lau, padron)
    sections, modelled_codes = municipal_sections(world, occ, act, padron, occ["year"])
    cno_p = load_interim_payload("ine_censo_ocupaciones")
    cno = cno_p["data"]
    groups, groups_modelled = municipal_sections(world, cno, act, padron, cno["year"], OCCUPATIONS)
    rates = rd_rates(rd, occ["provinces"])
    web = active().web_data_dir
    people, lenses, wonders, world_web, nation_yields = model_inputs(web)
    years = list(range(FIRST_YEAR, LAST_YEAR + 1))
    vintages = {"padron": vintage(padron_p["vintage"]), "census": vintage(occ_p["vintage"]),
                "rd": vintage(rd_p["vintage"]), "gdp": vintage(pib_p["vintage"]), "oficios": vintage(cno_p["vintage"])}
    out = doc(world, weights, pops, sections, modelled_codes, rates, padron, events, pib_p["data"], nation_yields,
              years, occ["year"], rd["year"], vintages, rd_sum(rd), (groups, groups_modelled, cno["nation"], cno["year"]))
    out = {"version": out.pop("version"), "id": model_id(out, people, lenses, wonders, world_web, nation_yields), **out}
    n = len(land_cells(world["owner"]))
    est = sum(1 for k in range(n) if any(out["modelled"][y][k] for y in out["modelled"]))
    print(f"    {n} land hexes, {est} with an estimated share; id {out['id']}")
    of_est = sum(1 for v in out["oficios"]["modelled"] if v)
    print(f"    trades: {of_est} hexes with an estimated share; " + ", ".join(f"{t} {sum(out['oficios'][t]):,}" for t in OFICIOS))
    for y in years[:-1]:
        got, ref = sum(out["pop"][str(y)]), out["spain_pop"][str(y)]
        print(f"    {y}: {got:,} residents on the hexes, Padrón {ref:,} ({got / ref - 1:+.4%})")
    write_web(FILE, out)

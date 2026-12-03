"""rci.json: what the Catastro has registered on each hex, residential, commercial or industrial, for the lens «Residencial,
comercial, industrial» and its meter (web/js/ext/rci; DECISIONS A158, E429–E431).

* **Classes** (E429, `CLASSES`, the one definition of the convention): R is the Catastro's residential use; C adds up
  commercial, offices, leisure and hospitality and shows; I is the industrial use. Grouping them in three is a game
  convention borrowed from SimCity. The measure is properties (units), which the Catastro gives for every use and
  municipality; their cadastral value is hidden for a use with fewer than 3 properties (DetalleCampos.pdf). Storage
  and parking, vacant land and the public uses stay out of the three and are counted apart (`others`).
* **Pooling** (E431): a hex adds up each class's units and the three classes' units of its municipalities, each by the
  share of its residents the hex holds (spain_land.pooled, E145's convention), and divides. A hex whose municipalities
  are all foral (Álava, Gipuzkoa, Bizkaia, Navarra keep their own cadastres) is null; a mixed hex leaves the foral part
  out. The build fails when the units the hexes hold drift from Spain's total by more than TOTAL_TOLERANCE (a
  municipality lost on the way), when a hex's shares do not add up to 1 or when a hex is null for another reason.
* **«Qué destaca»** (E430, `top`): the class whose share is furthest above Spain's, share ÷ Spain's share (the location
  quotient), when it is STANDS_OUT times Spain's or more (a game convention, the same that makes the meter say «N veces
  la parte de España»); below it the hex is `PLAIN`, «Ninguno destaca», index len(CLASSES). Ties go to R, then C,
  then I. R is 87 % of Spain and can never double, so it never stands out; a plain largest share would paint nearly
  every hex residential. In that view a class is named by `stands`, «Mucho uso industrial en el Catastro»: in small
  towns the source does not say what the industrial buildings are, so the legend names the registry's use and the
  description gives the count of each category (`count`), with the commercial hexes that are on the islands.
* **Municipal** (`municipal`): each map county's own three shares, so the panel can name a municipality next to its
  own figure and call the pooled one the hex's.
* **Leaders**: the LEADERS municipalities with the highest C and I shares among those with spain_expediciones.FLOOR
  Padrón residents or more (a stated convention).
"""

from __future__ import annotations

import gzip
import json
import math
import statistics
from pathlib import Path

from ..core.lang import Num, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.catastro import FORAL_PROVINCES, USES
from ..sources.es.provinces import PROVINCES, display_name
from . import spain_land
from .lenses import percentile_domain
from .spain import population_weights
from .spain_expediciones import FLOOR
from .spain_rutas import place_name
from .texts_es import DOMAIN_NOTE, vintage

REQUIRES = ["_world", "siane", "ine_padron", "catastro_municipios"]
FILE = "rci.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)
SOURCE = "catastro_municipios"

VERSION = 1
# `stands` names the class in «Qué destaca»: it says the Catastro's use, so a grey village whose sheds are registered
# industrial does not read as a factory town (E430).
CLASSES = [
    {"id": "r", "name": tr("Residencial", "Residential"), "uses": ["residencial"], "color": "#5fb36a",
     "stands": tr("Mucho uso residencial en el Catastro", "Much residential use in the Catastro")},
    {"id": "c", "name": tr("Comercial", "Commercial"), "uses": ["comercial", "oficinas", "hosteleria", "espectaculos"],
     "color": "#4c8fdc", "stands": tr("Mucho uso comercial en el Catastro", "Much commercial use in the Catastro")},
    {"id": "i", "name": tr("Industrial", "Industrial"), "uses": ["industrial"], "color": "#e3a93b",
     "stands": tr("Mucho uso industrial en el Catastro", "Much industrial use in the Catastro")},
]
IDS = [c["id"] for c in CLASSES]
STANDS_OUT = 2  # «Qué destaca»: a class stands out at this many times Spain's share (a game convention, E430); the
# description says «el doble» / "twice", so change its text with it
PLAIN = {"id": "n", "name": tr("Ninguno destaca", "Nothing stands out"), "color": "#8b8f86"}
# The uses outside the three, counted apart in the fold: storage and parking, vacant land, the public ones.
LEFT_OUT = {"almacen": ["almacen"], "solar": ["solar"],
            "publicos": ["cultural", "deportivo", "religioso", "sanidad", "singular"]}
if sorted([u for c in CLASSES for u in c["uses"]] + [u for us in LEFT_OUT.values() for u in us]) != sorted(USES):
    raise RuntimeError("CLASSES and LEFT_OUT must hold each of the Catastro's thirteen uses once")

DIGITS = 3  # a hex's share
NATIONAL_DIGITS = 4
TOTAL_TOLERANCE = 0.001  # the hexes' units of a class against Spain's total
SUM_TOLERANCE = 0.002  # a hex's three shares against 1
LEADERS = 3
SMALL = 500  # residents: the rural fact of the description is about municipalities under this
GZIP_BUDGET = 75_000  # lazy, loaded when the lens opens; half of it is `municipal`
ISLANDS = ("07", "35", "38")  # Baleares, Las Palmas, Santa Cruz de Tenerife: where the description places the C hexes


def class_units(rec: dict | None) -> list[int] | None:
    """[R, C, I] properties of a municipality's record, or None without one."""
    if not rec or not rec.get("uses"):
        return None
    return [sum(rec["uses"][u] for u in c["uses"]) for c in CLASSES]


def national(units: list) -> list[float]:
    """Spain's share of each class over the municipalities' [R, C, I] (each counted once)."""
    totals = [sum(u[k] for u in units if u) for k in range(len(CLASSES))]
    whole = sum(totals)
    return [t / whole for t in totals]


def shares(units: list, pops: list, weights: list) -> list[list]:
    """Per class, each hex's pooled share of the three classes' units (spain_land.pooled)."""
    return [spain_land.pooled([None if u is None else (u[k], sum(u)) for u in units], pops, weights, DIGITS)
            for k in range(len(CLASSES))]


def hex_units(units: list, pops: list, weights: list) -> list[float]:
    """Per class, the units the hexes hold between them: each municipality spread by its residents on each hex."""
    out = [0.0] * len(CLASSES)
    for parts in weights:
        for k, p in parts:
            if units[k] is None or not pops[k] or p <= 0:
                continue
            for j in range(len(CLASSES)):
                out[j] += units[k][j] * p / pops[k]
    return out


def top_of(row: list, nat: list) -> int | None:
    """The index of the class whose share most exceeds Spain's (share ÷ Spain's share; the first on a tie) when that
    quotient reaches STANDS_OUT, else len(CLASSES) (PLAIN); None without shares."""
    if any(v is None for v in row):
        return None
    lq = [v / n for v, n in zip(row, nat)]
    k = max(range(len(lq)), key=lambda k: (lq[k], -k))
    return k if lq[k] >= STANDS_OUT else len(CLASSES)


def guard(units: list, pops: list, weights: list, share: list, owner: list, foral: list) -> None:
    """Fail when the hexes lose units (a municipality without residents or hexes), when a hex's shares do not add up
    to 1, or when a land hex is null for a reason other than being all foral."""
    total = [sum(u[k] for u in units if u) for k in range(len(CLASSES))]
    held = hex_units(units, pops, weights)
    for c, t, h in zip(CLASSES, total, held):
        if t and abs(h - t) > TOTAL_TOLERANCE * t:
            raise RuntimeError(f"rci: the hexes hold {h:.0f} {c['id']} units of Spain's {t} (a municipality lost?)")
    for cell, row in enumerate(zip(*share)):
        if row[0] is not None and abs(sum(row) - 1) > SUM_TOLERANCE:
            raise RuntimeError(f"rci: hex {cell}'s shares add up to {sum(row)}")
        if row[0] is None and owner[cell] >= 0 and not all(foral[k] for k, p in weights[cell] if p > 0):
            raise RuntimeError(f"rci: land hex {cell} is null and not all foral")
        if row[0] is not None and owner[cell] < 0:
            raise RuntimeError(f"rci: hex {cell} off the land has a value")
    spain_land.check_nulls("rci", share[0], weights, owner, lambda k: foral[k])


def leaders(codes: list, units: list, residents: list, names: list, k: int, n: int = LEADERS) -> list[dict]:
    """The n municipalities with the highest share of class k among those with FLOOR residents or more."""
    rows = [(u[k] / sum(u), code, name, res) for code, u, res, name in zip(codes, units, residents, names)
            if u and sum(u) and (res or 0) >= FLOOR]
    rows.sort(key=lambda r: (-r[0], r[1]))
    return [{"code": code, "name": name, "share": round(s, DIGITS), "residents": res} for s, code, name, res in rows[:n]]


def small_industry(units: list, residents: list) -> float | None:
    """The median I share among the municipalities under SMALL residents (the description's rural fact)."""
    vals = [u[2] / sum(u) for u, r in zip(units, residents) if u and sum(u) and r is not None and r < SMALL]
    return statistics.median(vals) if vals else None


def municipal(units: list) -> dict:
    """Per class, each map county's (municipality's) own share of the three classes' units, DIGITS decimals; null
    without a Catastro record (foral). The fold puts it next to the hex's pooled figure, so a name and its own figure
    go together."""
    return {c["id"]: [None if not u or not sum(u) else round(u[k] / sum(u), DIGITS) for u in units]
            for k, c in enumerate(CLASSES)}


def tally(top: list, island: list) -> dict:
    """How many hexes «Qué destaca» paints in each category, and how many of the commercial ones are on the islands."""
    out = {c["id"]: top.count(k) for k, c in enumerate(CLASSES)} | {PLAIN["id"]: top.count(len(CLASSES))}
    return out | {"c_islands": sum(1 for k, isl in zip(top, island) if k == 1 and isl)}


def spain_others(munis: dict) -> dict:
    """Spain's units outside the three classes, by group, the rest of UURBANAS ("Otros usos") and UURBANAS."""
    out = {g: sum(r["uses"][u] for r in munis.values() for u in us) for g, us in LEFT_OUT.items()}
    total = int(sum(r["units"] or 0 for r in munis.values()))
    return out | {"otros": total - sum(sum(r["uses"].values()) for r in munis.values()), "total": total}


def value_share(munis: dict) -> dict:
    """Spain's share of each class by cadastral value over the values the Catastro shows, and the units whose value it
    hides (a use with fewer than 3 properties in a municipality, counted by the source for each part of a merger)."""
    value, hidden = [0.0] * len(CLASSES), 0
    for r in munis.values():
        for k, c in enumerate(CLASSES):
            for u in c["uses"]:
                value[k] += r["use_values"][u] or 0
                hidden += r["hidden_units"][u]
    whole = sum(value)
    return {c["id"]: round(v / whole, NATIONAL_DIGITS) for c, v in zip(CLASSES, value)} | {"hidden_units": hidden}


def small_pct(small: float) -> int:
    """The whole per cent the description states for the small towns' median, floored so that «el N % o más» holds
    for at least half of them (0.28994 → 28, not 29)."""
    return math.floor(small * 100 + 1e-9)


def texts(year: int, nat: list, small: float | None, count: dict) -> dict:
    when = tr("a 31 de diciembre de {y}", "as of 31 December {y}").format(y=str(year - 1))
    per100 = [Num(round(v * 100), 0) for v in nat]
    rural = tr(
        " En la mitad de los municipios de menos de {n} vecinos, el uso industrial del Catastro es el {m} % o más de "
        "los inmuebles de los tres usos; la estadística no dice qué son esos edificios.",
        " In half of the municipalities under {n} residents, the Catastro's industrial use is {m}% or more of the "
        "properties of the three uses; the statistic does not say what those buildings are.",
    ).format(n=SMALL, m=Num(small_pct(small), 0)) if small is not None else ""
    counts = tr(
        " En el mapa, {i} hexágonos tienen mucho uso industrial, {n} no destacan en nada y {c} tienen mucho uso "
        "comercial; {k} de estos últimos están en Baleares y Canarias.",
        " On the map, {i} hexes have much industrial use, {n} stand out in nothing and {c} have much commercial use; "
        "{k} of those are in the Balearic and Canary Islands.",
    ).format(i=Num(count["i"], 0), n=Num(count[PLAIN["id"]], 0), c=Num(count["c"], 0), k=Num(count["c_islands"], 0))
    return {
        "description": tr(
            "Inmuebles urbanos por uso (Dirección General del Catastro, estadística municipal {year}, {when}). "
            "Residencial es el uso residencial; Comercial suma los usos comercial, oficinas, ocio y hostelería y "
            "espectáculos; Industrial es el uso industrial. Juntarlos en tres es una convención del juego tomada de "
            "SimCity, no una clase del Catastro. Se cuentan inmuebles y no superficie: un piso y una nave cuentan uno "
            "cada uno, y el Catastro no publica en este fichero la superficie por uso. Las barras dicen qué hay "
            "registrado, no cuánta demanda hay. En España, de cada 100 inmuebles de los tres usos, {r} son "
            "residenciales, {c} comerciales y {i} industriales. «Qué destaca» pinta el uso cuya parte más supera a "
            "la de España (su parte ÷ la de España, el cociente de localización) cuando llega al doble de la de "
            "España, una convención del juego; si ninguno llega, «Ninguno destaca». Lo residencial no destaca nunca: "
            "son {r} de cada 100 en España y no pueden doblarse.{counts}{pool}{rural}{foral}",
            "Urban properties by use (Dirección General del Catastro, municipal statistics {year}, {when}). "
            "Residential is the residential use; Commercial adds up the commercial, office, leisure and hospitality "
            "and show uses; Industrial is the industrial use. Putting them in three is a game convention borrowed "
            "from SimCity, not a Catastro class. Properties are counted, not floor area: a flat and a factory count "
            "one each, and the Catastro publishes no floor area by use in this file. The bars say what is registered, "
            "not how much demand there is. In Spain, of every 100 properties of the three uses, {r} are residential, "
            "{c} commercial and {i} industrial. 'What stands out' paints the use whose share is furthest above "
            "Spain's (its share ÷ Spain's, the location quotient) when it reaches twice Spain's, a game "
            "convention; when none does, 'Nothing stands out'. Residential never stands out: it is {r} of every 100 "
            "in Spain and cannot double.{counts}{pool}{rural}{foral}",
        ).format(year=str(year), when=when, r=per100[0], c=per100[1], i=per100[2], rural=rural, counts=counts,
                 foral=spain_land.FORAL_NOTE,
                 pool=spain_land.POOLING.format(what=tr("los inmuebles de cada uso y los de los tres",
                                                        "the properties of each use and those of the three"))),
        "note": tr(
            "Cuenta los inmuebles que el Catastro registra en cada uso. Para el suelo clasificado como urbano, mira "
            "«Suelo urbano» (SIU); para lo construido visto desde el satélite, «Superficie construida (CORINE)».",
            "Counts the properties the Catastro registers in each use. For land zoned as urban, see 'Urban land' "
            "(SIU); for what is built as seen from the satellite, 'Built-up land (CORINE)'."),
    }


def document(codes: list, recs: list, pops: list, weights: list, owner: list, residents: list, names: list,
             munis: dict, year: int, vintage_, island: list | None = None) -> dict:
    """rci.json from the municipalities aligned with the map's counties (`codes`, their Catastro `recs`, their Padrón
    `pops` and the `weights` hexes spread them with), the Catastro's own records (`munis`, for Spain's totals) and,
    per hex, whether it is in ISLANDS (`island`, for the description's count; none when not given)."""
    foral = [c[:2] in FORAL_PROVINCES for c in codes]
    units = [class_units(r) for r in recs]
    share = shares(units, pops, weights)
    guard(units, pops, weights, share, owner, foral)
    every = [class_units(r) for r in munis.values()]
    nat = [round(v, NATIONAL_DIGITS) for v in national(every)]
    top = [top_of(list(row), nat) for row in zip(*share)]
    held = [(c, u, r, n) for c, u, r, n in zip(codes, units, residents, names) if u]
    lead = {CLASSES[k]["id"]: leaders([h[0] for h in held], [h[1] for h in held], [h[2] for h in held],
                                      [h[3] for h in held], k) for k in (1, 2)}
    small = small_industry([h[1] for h in held], [h[2] for h in held])
    count = tally(top, island or [False] * len(top))
    return {
        "version": VERSION, "vintage": vintage_, "year": year, "source": SOURCE,
        "classes": [dict(c) for c in CLASSES], "plain": dict(PLAIN), "stands_out": STANDS_OUT,
        "national": dict(zip(IDS, nat)),
        "share": dict(zip(IDS, share)), "top": top, "count": count, "municipal": municipal(units),
        "domains": {i: percentile_domain(s, False) for i, s in zip(IDS, share)},
        "others": spain_others(munis), "value_share": value_share(munis), "leaders": lead,
        "small_industry": None if small is None else round(small, DIGITS), "small_residents": SMALL, "floor": FLOOR,
        "foral": list(FORAL_PROVINCES), **texts(year, nat, small, count), "domain_note": DOMAIN_NOTE,
        "null_label": spain_land.FORAL,
    }


def build() -> None:
    world = load_interim("_world")
    lau = load_interim("siane")
    padron = load_interim("ine_padron")
    payload = load_interim_payload(SOURCE)
    cat = payload["data"]
    codes = world["counties"]
    spain_land.check_codes(cat, codes)
    proj = active().world_projection(world)
    pops, _, weights, _ = population_weights(world, proj, lau, padron)
    munis = cat["municipalities"]
    pm = padron["municipalities"]
    names = [place_name(pm.get(c, {}).get("display") or c, display_name(PROVINCES[c[:2]][1])) for c in codes]
    island = [o >= 0 and world["states"][o] in ISLANDS for o in world["owner"]]
    doc = document(codes, [munis.get(c) for c in codes], pops, weights, world["owner"], pops, names, munis,
                   cat["year"], vintage(payload["vintage"]), island)
    write_web(FILE, doc)
    nat, lead = doc["national"], doc["leaders"]
    print(f"    Spain R/C/I {nat}; C leaders {[(x['name'], x['share']) for x in lead['c']]}; "
          f"I leaders {[(x['name'], x['share']) for x in lead['i']]}; small towns' median I {doc['small_industry']}; "
          f"top {doc['count']}; "
          f"hidden units {doc['value_share']['hidden_units']}")


# ------------------------------------------------------------------ check

def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def problems(doc: dict, owner: list) -> list[str]:
    """What breaks rci.json's contract (docs/DATA_CONTRACTS.md) on a grid whose land is `owner` ≥ 0."""
    bad, n = [], len(owner)
    share, nat = doc.get("share", {}), doc.get("national", {})
    if [c["id"] for c in doc.get("classes", [])] != IDS or set(share) != set(IDS) or set(nat) != set(IDS):
        return ["classes, share or national are not r, c, i"]
    if any(len(share[i]) != n for i in IDS) or len(doc.get("top", [])) != n:
        return [f"arrays are not one per grid cell ({n})"]
    muni = doc.get("municipal", {})
    if set(muni) != set(IDS) or len({len(muni[i]) for i in IDS}) != 1:
        return ["municipal is not r, c, i of one length"]
    if wrong := [k for k, row in enumerate(zip(*(muni[i] for i in IDS)))
                 if (None in row and any(v is not None for v in row))
                 or (None not in row and abs(sum(row) - 1) > SUM_TOLERANCE)]:
        bad.append(f"{len(wrong)} municipalities whose shares are half null or do not add up to 1: {wrong[:5]}")
    nats = [nat[i] for i in IDS]
    rows = list(zip(*(share[i] for i in IDS)))
    if off := [c for c, row in enumerate(rows) if owner[c] < 0 and any(v is not None for v in row)]:
        bad.append(f"{len(off)} hexes off the land with a value: {off[:5]}")
    if half := [c for c, row in enumerate(rows) if (None in row) and any(v is not None for v in row)]:
        bad.append(f"{len(half)} hexes with some shares null: {half[:5]}")
    if wrong := [c for c, row in enumerate(rows) if None not in row and abs(sum(row) - 1) > SUM_TOLERANCE]:
        bad.append(f"{len(wrong)} hexes whose shares do not add up to 1: {wrong[:5]}")
    if doc.get("stands_out") != STANDS_OUT or doc.get("plain", {}).get("id") != PLAIN["id"]:
        bad.append(f"stands_out or plain are not {STANDS_OUT} and {PLAIN['id']!r}")
    if mism := [c for c, row in enumerate(rows) if doc["top"][c] != (None if None in row else top_of(list(row), nats))]:
        bad.append(f"{len(mism)} hexes whose top is not the location quotient's: {mism[:5]}")
    if {k: v for k, v in doc.get("count", {}).items() if k != "c_islands"} != \
            {c["id"]: doc["top"].count(k) for k, c in enumerate(CLASSES + [PLAIN])}:
        bad.append("count does not tally top")
    if abs(sum(nats) - 1) > SUM_TOLERANCE:
        bad.append(f"Spain's shares add up to {sum(nats)}")
    return bad


def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path, world_path = web_dir / FILE, web_dir / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else {}
    if world.get("country", {}).get("id") not in COUNTRIES:
        return []
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the lens «Residencial, comercial, industrial» is off)")]
    doc = json.loads(path.read_text())
    bad = problems(doc, world["owner"])
    size = _gz(path)
    if size > GZIP_BUDGET:
        bad.append(f"{size / 1e3:.0f} kB gzipped, over {GZIP_BUDGET / 1e3:.0f} kB")
    sources_path = web_dir / "sources.json"
    if sources_path.exists() and doc.get("source") not in {s["id"] for s in json.loads(sources_path.read_text())}:
        bad.append(f"source {doc.get('source')!r} not in sources.json")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad[:6]))]
    held = sum(v is not None for v in doc["share"]["r"])
    return [("PASS", f"{FILE}: {held} hexes with R/C/I shares (Spain {doc['national']}), {size / 1e3:.0f} kB gzipped")]

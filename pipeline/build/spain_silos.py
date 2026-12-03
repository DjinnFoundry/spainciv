"""silos.json: the State's wheat silos and granaries (Red Nacional de Silos y Graneros), for the lens «Silos del trigo»
(web/js/ext/silos), the land advisor's section, the daily game's clue and the Unciv mod's building (DECISIONS A176,
A177, E465-E468). The sources are Wikidata and FEGA (pipeline/sources/es/silos.py, which says what each gives).

* **What counts** (E465, E466): every Wikidata item that is part of the network and is a silo, a granary or a castle
  fitted out as a store (kind s, g, z), with a point and a year. Each goes to the hex of its point, as the great
  people's birthplaces do (spain_personajes.Placer); its province is that of the SIANE municipality its point falls
  in (the hex's owner only where no municipality holds the point: a hex on a border belongs to one province, and its
  units may stand in the next). Left out, by reason: no point, no year, another class, a point outside Spain.
* **No capacity per unit**: no open source gives one for each unit (Barciela 2007 lists them all, but its PDF forbids
  «tratamiento informático»). The lens counts units, never tonnes. Capacity appears only as FEGA's national total and,
  for the units FEGA still owns, its own figures (E465).
* **FEGA's tables** (E467): a unit FEGA owns or sold is marked where the hand-checked crosswalk of data/fega_silos.csv
  names its Wikidata item. An owned unit carries its row's tonnes and number of silos (a row of several silos names
  them all, and which silo holds which figure is not known); a sold unit, the years of the deeds that name it, and
  `g`, the number of units the deed's row names, when it names more than one (Lerma: two rows, two units, and which
  deed sold which is not known). Sales are counted by year only: no buyer, no price. `sold.rows` counts FEGA's dated
  rows and `sold.printed` is the count FEGA prints under them; how the two differ FEGA does not say.
* **Names**: FEGA prints its localities in capitals, some without accents («CACERES - CAPITAL»). The panel shows the
  municipality's name from SIANE where the locality is one in its province, «(capital)» where FEGA says so, and
  FEGA's words in title case otherwise; the CSV keeps FEGA's string.

The file is columnar (one array per field, in the order of `units.qid`), lazy (the lens and the advisor ask for it),
and in two languages through core/lang (silos.en.json).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.provinces import PROVINCES, fold_name
from ..sources.es.silos import LEGAL
from .spain_personajes import Placer
from .texts_es import EN_MONTHS, MONTHS, vintage

REQUIRES = ["_world", "siane", "wikidata_silos", "fega_silos"]
FILE = "silos.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
SOURCES = ["wikidata_silos", "fega_silos"]
YEARS = (1940, 1989)  # the lens's slider: the first and the last year of a unit in Wikidata (3 December 2026); check()
# fails on a unit outside them, so a new first or last year is looked at before the slider moves
KINDS = [("s", tr("Silo", "Silo")), ("g", tr("Granero", "Granary")),
         ("z", tr("Castillo acondicionado", "Castle fitted out as a store"))]
REASONS = ("no_coordinates", "no_year", "other_class", "outside")
WIKI = "https://es.wikipedia.org/wiki/{}"
TYPOLOGY = "https://es.wikipedia.org/wiki/Red_Nacional_de_Silos_y_Graneros#Tipolog%C3%ADas"
BARCIELA = "https://zaguan.unizar.es/record/88357"
# check()'s anchors: the silo of Córdoba (1950, type T) is on the hex of Córdoba; Aliud's is FEGA's, 30,000 t.
CORDOBA = ("Q19950632", "Córdoba", 1950)
ALIUD = ("Q99938175", 30000)


def units_of(items: list[dict], place) -> tuple[list[dict], dict]:
    """(the units on the map, each with its cell; the left-out counts by reason). `place(lon, lat)` is the hex or
    None. An item without a Spanish label stops the build: its name is shown in both languages and none is invented."""
    left = {r: 0 for r in REASONS}
    out = []
    for it in items:
        if it["kind"] is None:
            left["other_class"] += 1
            continue
        if not it["points"]:
            left["no_coordinates"] += 1
            continue
        if it["year"] is None:
            left["no_year"] += 1
            continue
        cell = place(*it["points"][0])
        if cell is None:
            left["outside"] += 1
            continue
        if not it["name"]:
            raise ValueError(f"{it['qid']} has no Spanish label: add it in Wikidata, or the build cannot name it")
        out.append({**it, "cell": cell})
    out.sort(key=lambda u: (u["year"], int(u["qid"][1:])))
    return out, left


def fega_marks(fega: dict) -> dict[str, dict]:
    """QID → what FEGA says of it: {"s": "owned", "t": the row's tonnes, "n": its silos} or {"s": "sold", "y": the
    years of the deeds that name it} plus "g": the most units one of those rows names, when it is more than one (the
    deed sold one of them or all, and the table does not say which)."""
    marks: dict[str, dict] = {}
    for r in fega["owned"]["rows"]:
        for q in r["qids"]:
            marks[q] = {"s": "owned", "t": sum(r["tonnes"]), "n": r["silos"]}
    for r in fega["sold"]["rows"]:
        for q in r["qids"]:
            if marks.get(q, {}).get("s") == "owned":
                raise ValueError(f"{q} is both owned and sold in data/fega_silos.csv")
            m = marks.setdefault(q, {"s": "sold", "y": []})
            m["y"] = sorted(set(m["y"]) | {r["deed_year"]})
            if len(r["qids"]) > 1:
                m["g"] = max(m.get("g", 0), len(r["qids"]))
    return marks


def province_of(placer: Placer, municipalities: list[dict], point) -> str | None:
    """The INE code of the province whose SIANE municipality holds the point, or None."""
    k = placer.index.locate(*placer.proj(*point))
    return municipalities[k]["state_fips"] if k >= 0 else None


def columns(units: list[dict], marks: dict[str, dict]) -> dict:
    """The units as one array per field (silos.json `units`)."""
    return {
        "qid": [u["qid"] for u in units], "name": [u["name"][:1].upper() + u["name"][1:] for u in units],
        "kind": [u["kind"] for u in units], "type": [u["type"] for u in units], "year": [u["year"] for u in units],
        "cell": [u["cell"] for u in units], "area": [round(u["area"]) if u["area"] else None for u in units],
        "demolished": [u["demolished"] for u in units], "wiki": [u["wiki"] for u in units],
        "fega": [marks.get(u["qid"]) for u in units],
    }


def by_year(units: list[dict]) -> dict:
    """Units put in service per year: `silos` (silos and castles) and `graneros`."""
    out = {"silos": Counter(), "graneros": Counter()}
    for u in units:
        out["graneros" if u["kind"] == "g" else "silos"][str(u["year"])] += 1
    return {k: dict(sorted(v.items())) for k, v in out.items()}


PROVINCE_BY_FOLD = {fold_name(name): code for code, (_, name) in PROVINCES.items()}
CAPITAL = re.compile(r"\s*-?\s*CAPITAL$")
LOWER = {"de", "del", "la", "las", "los", "el", "y"}  # inside a place name, as Spanish writes them


def title(text: str) -> str:
    """FEGA's capitals in title case, the particles in lower case after the first word: «OSMA LA RASA» → «Osma la
    Rasa»."""
    words = text.lower().split()
    return " ".join(w if k and w in LOWER else w[:1].upper() + w[1:] for k, w in enumerate(words))


def place_names(municipalities: list[dict]):
    """name(locality, province) → (the locality as the panel shows it, the province's name). The municipality's name
    (SIANE) where FEGA's locality is one of its province, «(capital)» where FEGA says so; FEGA's words in title case
    otherwise. A province that is not one of Spain's stops the build."""
    by_fold = {(fold_name(m["name"]), m["state_fips"]): m["name"] for m in municipalities}

    def name(locality: str, province: str) -> tuple[str, str]:
        code = PROVINCE_BY_FOLD.get(fold_name(province))
        if code is None:
            raise ValueError(f"data/fega_silos.csv: {province!r} is not a province")
        bare = CAPITAL.sub("", locality)
        shown = by_fold.get((fold_name(bare), code)) or title(bare)
        return (f"{shown} (capital)" if bare != locality else shown), PROVINCES[code][1]

    return name


def month_text(iso: str, lang: str) -> str:
    """'2026-02' as «febrero de 2026» / "February 2026"."""
    y, m = iso.split("-")
    return f"{MONTHS[int(m) - 1]} de {y}" if lang == "es" else f"{EN_MONTHS[int(m) - 1]} {y}"


def texts(wd: dict, fega: dict) -> dict:
    """The panel's texts that carry data (core/lang): the rules, the note on the two counts and the source lines."""
    p = fega["page"]
    return {
        "rules": tr(
            "Cuenta los elementos de Wikidata que forman parte (P361) de la Red Nacional de Silos y Graneros: silos, "
            "graneros y castillos acondicionados como almacén, cada uno en el hexágono de sus coordenadas y en el año "
            "de su puesta en servicio (P571, que Wikidata cita de Barciela, 2007, columna «Puesta en servicio»). Un "
            "castillo tiene dos fechas, la suya y la de la red: cuenta la de la red. La provincia de cada unidad es la "
            "del municipio donde están sus coordenadas. El tipo es el de la clasificación del SENPA (P149) y la "
            "superficie, la planta en m² (P2046, del SENPA, 1978): no es capacidad.",
            "Counts the Wikidata items that are part of (P361) the Red Nacional de Silos y Graneros: silos, granaries "
            "and castles fitted out as stores, each on the hex of its coordinates and in the year it was put in "
            "service (P571, which Wikidata cites from Barciela, 2007, column «Puesta en servicio»). A castle has two "
            "dates, its own and the network's: the network's counts. The province of each unit is that of the "
            "municipality its coordinates fall in. The type is SENPA's classification (P149) and the area is the "
            "floor area in m² (P2046, from SENPA, 1978): it is not capacity."),
        "counts": tr(
            "Las dos cuentas no se cruzan una a una: Wikidata incluye los castillos y {outside} unidades fechadas "
            "fuera de los años del FEGA.",
            "The two counts do not match one to one: Wikidata includes the castles and {outside} units dated outside "
            "FEGA's years.").format(outside=wd["outside_years"]),
        "owned_gap": tr(
            "La página del FEGA dice que le quedan {page} unidades; su tabla de {{as_of}} lista {units}.",
            "FEGA's page says it has {page} units left; its table of {{as_of}} lists {units}.").format(
            page=p["page_units"], units=fega["owned"]["total"]["units"]).map(
            lambda text, lang: text.replace("{as_of}", month_text(fega["owned"]["as_of"], lang))),
        "no_capacity": tr(
            "Ninguna fuente abierta da la capacidad de cada unidad. El libro de Barciela (2007), que la lista, no "
            "permite su tratamiento informático; la clasificación del SENPA (1978) no está en línea.",
            "No open source gives the capacity of each unit. Barciela's book (2007), which lists it, does not allow "
            "its computer processing; SENPA's classification (1978) is not online."),
        "privacy": tr(
            "De las ventas solo se cuenta el año de la escritura: el FEGA publica también comprador y precio, y entre "
            "los compradores hay particulares.",
            "Sales are counted by the year of the deed only: FEGA also publishes buyer and price, and some buyers are "
            "private people."),
    }


def build() -> None:
    world = load_interim("_world")
    wd_payload, fega_payload = load_interim_payload("wikidata_silos"), load_interim_payload("fega_silos")
    wd, fega = wd_payload["data"], fega_payload["data"]
    grid = HexGrid(**world["grid"])
    municipalities = load_interim("siane")["municipalities"]
    placer = Placer(active().world_projection(world), grid, world["owner"], municipalities)
    place = place_names(municipalities)
    units, left = units_of(wd["items"], placer.cell)
    marks = fega_marks(fega)
    on_map = {u["qid"] for u in units}
    per_hex = Counter(u["cell"] for u in units)
    provinces = Counter(province_of(placer, municipalities, u["points"][0]) or world["states"][world["owner"][u["cell"]]]
                        for u in units)
    items = wd["items"]
    counts = {"items": len(items), "silos": sum(i["kind"] in ("s", "z") for i in items),
              "castles": sum(i["kind"] == "z" for i in items), "graneros": sum(i["kind"] == "g" for i in items),
              "dated": sum(i["year"] is not None for i in items), "located": sum(bool(i["points"]) for i in items),
              "demolished": sum(i["demolished"] for i in items), "wiki": sum(bool(i["wiki"]) for i in items),
              "area": sum(i["area"] is not None for i in items)}
    counts["outside_years"] = sum(i["kind"] in ("s", "g") and i["year"] is not None
                                  and not fega["page"]["from"] <= i["year"] <= fega["page"]["to"] for i in items)
    sold = fega["sold"]["rows"]
    sold_years = Counter(str(r["deed_year"]) for r in sold)
    p = fega["page"]
    owned = fega["owned"]
    doc = {
        "version": VERSION, "sources": SOURCES, "retrieved": wd["retrieved"],
        "vintage": vintage(wd_payload["vintage"]), "years": list(YEARS),
        "kinds": [{"id": k, "name": name} for k, name in KINDS],
        "wikidata": counts,
        "fega": {**{k: p[k] for k in ("silos", "graneros", "tonnes", "from", "to", "red_basica", "sale_from",
                                       "page_units", "updated")},
                 "url": fega["urls"]["silos-parcelas.html"], "legal": LEGAL, "retrieved": fega["retrieved"],
                 "owned": {"as_of": owned["as_of"], "units": owned["total"]["units"], "silos": owned["total"]["silos"],
                           "tonnes": owned["total"]["tonnes"], "url": owned["url"],
                           "rows": [dict(zip(("locality", "province"), place(r["locality"], r["province"])),
                                         silos=r["silos"], tonnes=r["tonnes"], qids=[q for q in r["qids"] if q in on_map])
                                    for r in owned["rows"]]},
                 "sold": {"rows": len(sold), "printed": fega["sold"]["printed"],
                          "by_year": dict(sorted(sold_years.items())), "url": fega["sold"]["url"]}},
        "units": columns(units, marks),
        "by_year": by_year(units),
        "by_province": dict(sorted(provinces.items(), key=lambda kv: (-kv[1], kv[0]))),
        "left_out": left, "domain_max": max(per_hex.values()),
        "links": {"typology": TYPOLOGY, "barciela": BARCIELA, "wiki": WIKI},
        **texts(counts, fega),
    }
    write_web(FILE, doc)
    fega_on_map = Counter(m["s"] for q, m in marks.items() if q in on_map)
    print(f"    {len(units)} units on the map of {len(items)} items; left out {left}; at most {doc['domain_max']} in a "
          f"hex; FEGA marks {dict(fega_on_map)}")


# --- check -----------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """The columns all as long as `qid`; every unit on a Spanish land hex, of a known kind and with a year inside
    YEARS; the units and left_out adding up to the interim's items; by_year and by_province adding up to the units;
    domain_max the most of any hex; FEGA's owned rows adding up to its tonnes; no buyer or price anywhere; the silo of
    Córdoba on the hex of Córdoba in 1950; Aliud's silo FEGA's, 30,000 t. Nothing outside Spain."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the wheat silos lens is off)")] if is_es else []
    doc = json.loads(path.read_text())
    world = json.loads((web_dir / "world.json").read_text())
    owner, county, counties = world["owner"], world["county"], world["counties"]
    u, bad = doc["units"], []
    n = len(u["qid"])
    if odd := [k for k, v in u.items() if len(v) != n]:
        bad.append(f"columns of another length: {odd}")
    if off := [q for q, c in zip(u["qid"], u["cell"]) if not (0 <= c < len(owner) and owner[c] >= 0)]:
        bad.append(f"{len(off)} units off Spanish land ({', '.join(off[:5])})")
    if odd := [q for q, k, y in zip(u["qid"], u["kind"], u["year"])
               if k not in ("s", "g", "z") or not (YEARS[0] <= y <= YEARS[1])]:
        bad.append(f"{len(odd)} units of no kind or outside {YEARS} ({', '.join(odd[:5])})")
    years = sum(sum(v.values()) for v in doc["by_year"].values())
    if years != n or sum(doc["by_province"].values()) != n:
        bad.append(f"by_year ({years}) or by_province ({sum(doc['by_province'].values())}) do not add up to {n} units")
    if doc["domain_max"] != max(Counter(u["cell"]).values()):
        bad.append(f"domain_max {doc['domain_max']} is not the most units of a hex")
    owned = doc["fega"]["owned"]
    if sum(sum(r["tonnes"]) for r in owned["rows"]) != owned["tonnes"]:
        bad.append(f"FEGA's owned rows do not add up to {owned['tonnes']} t")
    sold = doc["fega"]["sold"]
    if not 0 < sold["printed"] <= sold["rows"] or sum(sold["by_year"].values()) != sold["rows"]:
        bad.append(f"FEGA's sales: {sold['printed']} printed and {sold['rows']} rows do not fit {sold['by_year']}")
    if any(k in json.dumps(doc["fega"]).lower() for k in ('"buyer"', '"comprador"', '"price"', '"importe"')):
        bad.append("a buyer or a price reached the file")
    by = dict(zip(u["qid"], range(n)))
    q, town, year = CORDOBA
    if q not in by or counties[county[u["cell"][by[q]]]]["name"] != town or u["year"][by[q]] != year:
        bad.append(f"the silo of Córdoba ({q}) is not on the hex of {town} in {year}")
    q, t = ALIUD
    if q not in by or (u["fega"][by[q]] or {}).get("t") != t:
        bad.append(f"Aliud's silo ({q}) is not FEGA's {t} t")
    out = []
    try:
        src = load_interim("wikidata_silos")
    except FileNotFoundError:
        out.append(("NOTE", f"{FILE}: no wikidata_silos interim; the counts are not checked against its items"))
    else:
        if n + sum(doc["left_out"].values()) != len(src["items"]):
            bad.append(f"{n} units and {sum(doc['left_out'].values())} left out do not add up to {len(src['items'])} items")
    out.append(("NOTE", f"{FILE}: left out " + ", ".join(f"{k} {v}" for k, v in doc["left_out"].items())))
    if owned["units"] != doc["fega"]["page_units"]:
        out.append(("NOTE", f"{FILE}: FEGA's page says {doc['fega']['page_units']} units, its table lists "
                            f"{owned['units']} (shown in the panel)"))
    if bad:
        return out + [("FAIL", f"{FILE}: " + "; ".join(bad))]
    marked = Counter((m or {}).get("s") for m in u["fega"])
    return out + [("PASS", f"{FILE}: {n} units on land hexes, {min(u['year'])} to {max(u['year'])}; FEGA owned "
                           f"{marked['owned']}, sold {marked['sold']}; the silo of Córdoba in Córdoba, Aliud 30,000 t")]


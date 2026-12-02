"""Land classification of the town plans, from the Ministry's Sistema de Información Urbana (DECISIONS E275–E277,
F114).

* **Lenses** (`lenses()`, called by spain.py): the share of a hex's classified land that is urban (`suelo_urbano`) or
  zoned for development (`suelo_urbanizable`), measured on the SIU polygons (geo.polygon_cells), and the age of the
  municipality's planning instrument in force (`plan_age`). A hex has a share only when the SIU classifies at least
  MIN_COVER of its land (classified km² ÷ lenses.land_km2): below that, a corner of one covered municipality would stand
  for the whole hex. The age belongs to a municipality, so a hex takes that of the municipality with most of its
  residents in it among those with a plan (spain_land.largest_part), as the age of the cadastral valuation does. The
  map and the age can describe different plans: the polygons are those of the plan the SIU digitised, the age is that
  of the instrument in force in the SIU's planning list. `plan_mismatch` counts the mapped municipalities where they
  differ, and the three descriptions and the advisor state it.
* **clasificacion_suelo.json** (`build()`), for the Land advisor: Spain's published shares, the coverage, each
  province's shares (Σ km² of a class ÷ Σ km² classified), the planning instruments by type and decade, the years the
  SIU last updated the municipalities (first, median, last), the plan mismatch and the legal text of each class.

Non-developable land is not a lens of its own: it is 95.7 % of the classified land and its map would be the urban
lens's inverse. The build fails when a land hex is null although municipalities with a map hold 6 of its 7 samples, and
when the hexes' Spain totals drift from the published row.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import median

from ..core.hexgrid import HexGrid
from ..core.geo import polygon_cells
from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.siu_clases_suelo import FIGURES, area_km2
from .lenses import LAND_LENSES, land_km2
from .spain_daily import share_text
from .spain_land import largest_part
from .spain_national import national
from .texts_es import date_text, vintage

SOURCES = ["siu_clases_suelo"]  # what spain.py needs for the lenses
REQUIRES = ["_world", "siane", "ine_padron", "siu_clases_suelo"]
FILE = "clasificacion_suelo"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

STEP_KM = 0.25  # scanline step of polygon_cells (A94)
MIN_COVER = 0.5  # a hex has a share when the SIU classifies at least this share of its land (E275)
COVERED_SAMPLES = 6  # of the 7 samples of a hex (world["county_samples"]): see check_covered
TOTAL_PP = 0.2  # the hexes' Spain shares may differ from the published row by this many percentage points
OLDEST_PLAN = 1960  # check: no planning instrument in force is older (the oldest in plan_mun is from 1964)
LENS_IDS = ("suelo_urbano", "suelo_urbanizable", "plan_age")

# The four groups the map and the advisor show, each from the SIU's six classes.
GROUPS = {
    "urbano": ("urbano_consolidado", "urbano_no_consolidado"),
    "urbanizable": ("urbanizable_delimitado", "urbanizable_no_delimitado"),
    "no_urbanizable": ("no_urbanizable",),
    "sistemas_generales": ("sistemas_generales",),
}

LAW = tr(
    "La ley estatal no clasifica el suelo: solo distingue dos situaciones básicas, suelo rural y suelo urbanizado "
    "(art. 21 del TRLSRU, RDL 7/2015), que no son lo construido que mide CORINE. Las clases las "
    "fija la ley de cada comunidad autónoma (STC 61/1997) y las aplica el plan de cada municipio. El SIU las reúne con "
    "nombres comunes: en varias comunidades el no urbanizable se llama rústico.",
    "State law does not classify land: it only distinguishes two basic situations, rural land and urbanised land "
    "(art. 21 of the TRLSRU, RDL 7/2015), which are not the built-up land CORINE measures. The classes are "
    "set by each autonomous community's law (STC 61/1997) and applied by each municipality's plan. The SIU gathers "
    "them under common names: in several communities non-developable land is called rustic.")

CLASSES = {
    "urbano": {
        "name": tr("Urbano", "Urban"), "color": "#e07b3c",
        "description": tr(
            "el que el plan reconoce ya integrado en la trama urbana, con servicios o edificado. El consolidado está "
            "listo para edificar; el no consolidado necesita antes obras de urbanización o de reforma.",
            "land the plan recognises as already part of the urban fabric, serviced or built on. Consolidated urban "
            "land is ready to build on; non-consolidated land first needs urbanisation or renewal works."),
    },
    "urbanizable": {
        "name": tr("Urbanizable", "Zoned for development"), "color": "#e9c46a",
        "description": tr(
            "el que el plan abre a la urbanización. El delimitado o sectorizado tiene ya sus sectores y se desarrolla "
            "con un plan parcial; el no delimitado necesita antes que se delimite el sector. Mientras no se urbaniza "
            "sigue en situación de suelo rural (art. 21.2.b TRLSRU).",
            "land the plan opens to urbanisation. Delimited (or sectorised) land already has its sectors and is "
            "developed through a partial plan; non-delimited land first needs its sector drawn. Until it is urbanised "
            "it stays in the situation of rural land (art. 21.2.b TRLSRU)."),
    },
    "no_urbanizable": {
        "name": tr("No urbanizable", "Non-developable"), "color": "#5f8f4e",
        "description": tr(
            "el que el plan preserva de la urbanización, por protección (natural, de paisaje, de riesgos, del dominio "
            "público) o porque no lo necesita; por lo general solo admite construcciones ligadas al campo y usos de "
            "interés público.",
            "land the plan keeps from urbanisation, for protection (nature, landscape, hazards, public domain) or "
            "because it does not need it; as a rule it only admits buildings tied to farming and uses of public "
            "interest."),
    },
    "sistemas_generales": {
        "name": tr("Sistemas generales y otros", "General systems and other"), "color": "#8a8fa3",
        "short": tr("Sistemas generales", "General systems"),  # the advisor's tile label
        "description": tr(
            "grandes dotaciones e infraestructuras y suelo que el SIU no asigna a ninguna clase («Sistemas Generales "
            "y otros suelos no adscritos», metadatos del SIU).",
            "large public facilities and infrastructure, and land the SIU gives no class (\"Sistemas Generales y "
            "otros suelos no adscritos\", SIU metadata)."),
    },
}

NO_MAP = tr("Sin dato: el SIU clasifica menos de la mitad de su tierra (municipios sin planeamiento general o sin "
            "mapa en el SIU)",
            "No figure: the SIU classifies less than half of its land (municipalities without a general planning "
            "instrument or without a SIU map)")
NO_PLAN = tr("Sin planeamiento general", "No general plan")
FIGURE_NAMES = tr("Plan General, Normas Subsidiarias o Delimitación de Suelo Urbano",
                  "Plan General, Normas Subsidiarias or Delimitación de Suelo Urbano")


def group_shares(km2: dict[str, float]) -> dict[str, float]:
    """{group: km²} from {SIU class: km²}."""
    return {g: sum(km2.get(c, 0.0) for c in classes) for g, classes in GROUPS.items()}


def class_cells(features: list[dict], proj, grid: HexGrid, step_km: float = STEP_KM) -> list[dict[str, float]]:
    """Per grid cell, the km² of each group the SIU polygons put in it: each polygon's measured area shared among the
    cells it covers (geo.polygon_cells)."""
    out: list[dict[str, float]] = [{} for _ in range(grid.size)]
    group_of = {c: g for g, classes in GROUPS.items() for c in classes}
    for f in features:
        rings = [[proj(lon, lat) for lon, lat in r] for r in f["rings"]]
        g = group_of[f["class"]]
        for c, a in polygon_cells(rings, f["area_km2"], grid, step_km).items():
            out[c][g] = out[c].get(g, 0.0) + a
    return out


def hex_shares(cells: list[dict], land: list[float], owner: list[int], group: str) -> list:
    """Share of each land hex's classified km² that is `group`, or None when the SIU classifies less than MIN_COVER of
    its land."""
    out = []
    for c, km2 in enumerate(cells):
        total = sum(km2.values())
        ok = owner[c] >= 0 and total > 0 and total >= MIN_COVER * land[c]
        out.append(round(km2.get(group, 0.0) / total, 4) if ok else None)
    return out


def check_covered(values: list, samples: list[list[int]], covered: list[bool], owner: list[int]) -> None:
    """Fail when a land hex is null although municipalities with a SIU map hold at least COVERED_SAMPLES of its
    samples: the SIU then classifies most of its land, and a null says polygons went missing. Seven samples measure the
    land roughly (4 of 7 is 57 %, and such hexes measure 43-50 % classified), hence the margin."""
    bad = [c for c, v in enumerate(values)
           if v is None and owner[c] >= 0 and sum(1 for k in samples[c] if k >= 0 and covered[k]) >= COVERED_SAMPLES]
    if bad:
        raise RuntimeError(f"suelo_urbano: {len(bad)} land hexes are null although municipalities with a SIU map hold "
                           f"{COVERED_SAMPLES} or more of their samples, e.g. cells {bad[:8]}")


def spain_totals(cells: list[dict], values: list) -> dict[str, float]:
    """Spain's group shares (%) over the hexes that have a value: Σ km² of a group ÷ Σ km² classified."""
    km2 = Counter()
    for c, v in enumerate(values):
        if v is not None:
            km2.update(cells[c])
    total = sum(km2.values())
    return {g: 100 * km2[g] / total for g in GROUPS} if total else {}


def check_totals(hexes: dict[str, float], nation: dict[str, float]) -> None:
    """Fail when the hexes' Spain shares differ from the published row by more than TOTAL_PP."""
    published = group_shares(nation)
    off = {g: round(hexes.get(g, 0) - published[g], 3) for g in ("urbano", "urbanizable")
           if abs(hexes.get(g, 0) - published[g]) > TOTAL_PP}
    if off:
        raise RuntimeError(f"siu_clases_suelo: the hexes' Spain shares drift from clases_suelo_nac by {off} pp")


def plan_years(plans: dict, snapshot: str) -> tuple[int, dict[str, int | None]]:
    """(the plan list's year, {code: years since the instrument in force was approved}; None without a plan)."""
    year = int(snapshot[:4])
    return year, {code: year - p["year"] if p["year"] else None for code, p in plans.items()}


def plan_mismatch(siu: dict) -> dict[str, int]:
    """The mapped municipalities whose drawn plan (clases_suelo_mun «Planeamiento», e.g. 'Normas Subsidiarias (1983)')
    is not the instrument in force of plan_mun, by type or by year: {"municipalities": n, "newer": those where the plan
    in force is the more recent, "of": municipalities with a map}."""
    mapped = {f["code"] for f in siu["features"]}
    n = newer = 0
    for code in mapped:
        drawn, now = siu["municipalities"].get(code) or {}, siu["plans"][code]
        figure = FIGURES.get((drawn.get("plan") or "").split(" (")[0])
        if (figure, drawn.get("plan_year")) != (now["figure"], now["year"]):
            n += 1
            newer += (now["year"] or 0) > (drawn.get("plan_year") or 0)
    return {"municipalities": n, "newer": newer, "of": len(mapped)}


def mismatch_texts(m: dict[str, int]) -> tuple:
    """(what the two class lenses say, what the age lens says) about `plan_mismatch`."""
    on_map = tr(
        "En {n} de los {of} municipios con mapa, el plan dibujado no es la figura vigente de la lista de planeamiento "
        "del SIU (es de otro tipo o de otro año; en {newer} la vigente es más reciente): la lente Antigüedad del "
        "planeamiento fecha la vigente, no la del mapa.",
        "In {n} of the {of} mapped municipalities, the plan drawn is not the instrument in force in the SIU's planning "
        "list (another type or another year; in {newer} the one in force is more recent): the Age of the town plan "
        "lens dates the one in force, not the one on the map.")
    on_age = tr(
        "En {n} de los {of} municipios con mapa, la figura vigente no es el plan que dibujan las lentes de suelo "
        "urbano y urbanizable (en {newer} la vigente es más reciente). FECHAFIGURA es la fecha que registra el SIU y "
        "a veces es la de un texto refundido, no la de un plan nuevo.",
        "In {n} of the {of} mapped municipalities, the instrument in force is not the plan the urban and zoned land "
        "lenses draw (in {newer} the one in force is more recent). FECHAFIGURA is the date the SIU records, and it is "
        "sometimes that of a consolidated text (texto refundido), not of a new plan.")
    values = {"n": m["municipalities"], "newer": m["newer"], "of": m["of"]}
    return on_map.format(**values), on_age.format(**values)


def lenses(world: dict, weights: list, geoids: list[str], pops: list, proj, grid: HexGrid) -> list[dict]:
    """The three lenses, in the order of the lens list."""
    payload = load_interim_payload("siu_clases_suelo")
    siu = payload["data"]
    owner, samples = world["owner"], world["county_samples"]
    cells = class_cells(siu["features"], proj, grid)
    land = [land_km2(grid, s) if o >= 0 else 0.0 for s, o in zip(samples, owner)]
    urban = hex_shares(cells, land, owner, "urbano")
    zoned = hex_shares(cells, land, owner, "urbanizable")
    covered_codes = {f["code"] for f in siu["features"]}
    check_covered(urban, samples, [g in covered_codes for g in geoids], owner)
    hexes = spain_totals(cells, urban)
    check_totals(hexes, siu["nation"])
    print(f"    SIU: {sum(v is not None for v in urban)} hexes with a share; Spain over them: urbano "
          f"{hexes['urbano']:.2f} %, urbanizable {hexes['urbanizable']:.2f} % (published "
          f"{group_shares(siu['nation'])['urbano']:.2f} %, {group_shares(siu['nation'])['urbanizable']:.2f} %)")

    year, ages = plan_years(siu["plans"], siu["plans_snapshot"])
    age = largest_part([ages.get(g) for g in geoids], weights)
    published = {g: v / 100 for g, v in group_shares(siu["nation"]).items()}
    nation = siu["nation"]
    updated = sorted(m["updated"] for m in siu["municipalities"].values() if m["updated"])
    n_plans = Counter(p["figure"] for p in siu["plans"].values())
    on_map, on_age = mismatch_texts(plan_mismatch(siu))
    coverage = tr("{n} de {of} municipios tienen mapa en el SIU; los demás no tienen planeamiento general o el SIU no "
                  "lo ha digitalizado, y sus hexágonos no tienen dato.",
                  "{n} of {of} municipalities have a SIU map; the others have no general planning instrument or the "
                  "SIU has not digitised it, and their hexes have no figure.").format(n=len(covered_codes), of=len(siu["plans"]))
    rule = tr("Un hexágono suma los km² de cada clase de los polígonos que caen en él y divide por los km² "
              "clasificados; solo tiene dato si el SIU clasifica al menos la mitad de su tierra (convención del mapa).",
              "A hex adds up the km² of each class of the polygons that fall in it and divides by the classified km²; "
              "it has a figure only when the SIU classifies at least half of its land (a convention of this map).")
    dated = tr("El SIU actualizó cada municipio en una fecha distinta, entre {first} y {last}.",
               "The SIU updated each municipality on a different date, between {first} and {last}.").format(
        first=updated[0][:4], last=updated[-1][:4])
    common = {"group": "land", "icon": None, "higher_is": "neutral", "source": "siu_clases_suelo",
              "null_label": NO_MAP}
    return [
        {"id": "suelo_urbano", **common, "name": tr("Suelo urbano", "Urban land"), "emoji": "🏘️",
         "unit": tr("del suelo clasificado", "of classified land"), "format": "pct", "scale": "linear",
         "ramp": LAND_LENSES["developed"][1]["ramp"],
         "note": tr("Lo que el plan clasifica, no lo construido: compárala con «Superficie construida (CORINE)».",
                    "What the plan classifies, not what is built: compare it with “Built-up land (CORINE)”."),
         "description": tr(
             "Parte del suelo clasificado por el planeamiento que es suelo urbano, consolidado o no (Sistema de "
             "Información Urbana del Ministerio de Vivienda; en España, {spain}, del que {cons} es consolidado y "
             "{nocons} no consolidado). {urban} El resto es sobre todo suelo no urbanizable ({nourb} en España). {no_urb} Es una "
             "clase legal: un suelo urbano puede estar sin edificar y uno no urbanizable puede tener casas. {law} "
             "{rule} {coverage} {on_map} {dated}",
             "Share of the land classified by the town plans that is urban land, consolidated or not (Sistema de "
             "Información Urbana, Ministerio de Vivienda; Spain: {spain}, of which {cons} consolidated and "
             "{nocons} non-consolidated). {urban} The rest is mostly non-developable land ({nourb} in Spain). {no_urb} It is a "
             "legal class: urban land can be unbuilt and non-developable land can have houses. {law} {rule} "
             "{coverage} {on_map} {dated}",
         ).format(spain=share_text(published["urbano"]), cons=share_text(nation["urbano_consolidado"] / 100),
                  nocons=share_text(nation["urbano_no_consolidado"] / 100),
                  nourb=share_text(published["no_urbanizable"]), urban=tr("El suelo urbano es ", "Urban land is ") + CLASSES["urbano"]["description"],
                  no_urb=tr("El no urbanizable es ", "Non-developable land is ") + CLASSES["no_urbanizable"]["description"], law=LAW, rule=rule, coverage=coverage, on_map=on_map, dated=dated),
         "values": urban, **national(published["urbano"], "source", 4)},
        {"id": "suelo_urbanizable", **common, "name": tr("Suelo urbanizable", "Land zoned for development"),
         "emoji": "🏗️", "unit": tr("del suelo clasificado", "of classified land"), "format": "pct",
         "scale": "linear", "ramp": ["#1a1408", "#3d2f0f", "#6b5216", "#a07a1f", "#d4a72c", "#f5e3a3"],
         "note": tr("La reserva de los planes para barrios nuevos, no lo que se está construyendo.",
                    "The plans' reserve for new neighbourhoods, not what is being built."),
         "description": tr(
             "Parte del suelo clasificado por el planeamiento que es urbanizable (Sistema de Información Urbana del "
             "Ministerio de Vivienda; en España, {spain}, del que {deli} es delimitado o sectorizado y {nodeli} no "
             "delimitado). "
             "Es la reserva de suelo para barrios nuevos. {zoned} {law} {rule} {coverage} {on_map} {dated}",
             "Share of the land classified by the town plans that is zoned for development (Sistema de Información "
             "Urbana, Ministerio de Vivienda; Spain: {spain}, of which {deli} delimited or sectorised "
             "and {nodeli} non-delimited). It is the reserve of land for new neighbourhoods. {zoned} {law} {rule} {coverage} "
             "{on_map} {dated}",
         ).format(spain=share_text(published["urbanizable"]), deli=share_text(nation["urbanizable_delimitado"] / 100),
                  nodeli=share_text(nation["urbanizable_no_delimitado"] / 100),
                  zoned=tr("El urbanizable es ", "Land zoned for development is ") + CLASSES["urbanizable"]["description"], law=LAW, rule=rule, coverage=coverage, on_map=on_map, dated=dated),
         "values": zoned, **national(published["urbanizable"], "source", 4)},
        {"id": "plan_age", **common, "name": tr("Antigüedad del planeamiento", "Age of the town plan"), "emoji": "📜",
         "unit": tr("años desde la aprobación del plan vigente", "years since the plan in force was approved"),
         "format": "years", "decimals": 0, "scale": "linear", "null_label": NO_PLAN,
         "ramp": ["#10202a", "#1f4155", "#336a80", "#5b95a6", "#9cc3c9", "#e1f0ef"],
         "description": tr(
             "Años desde que se aprobó la figura de planeamiento general vigente del municipio ({figures}): {year} "
             "menos su año (campo FECHAFIGURA de la lista de planeamiento del SIU del {day}). {pg} municipios tienen "
             "Plan General, {ns} Normas Subsidiarias, {ds} Delimitación de Suelo Urbano y {sp} ninguna; la mitad de "
             "las figuras son de {med} o antes. Un año es de un municipio y no se promedia: el hexágono lleva el del "
             "municipio con más residentes en él entre los que tienen planeamiento. Los municipios sin mapa en el SIU "
             "también tienen antigüedad. {on_age}",
             "Years since the municipality's general planning instrument in force was approved ({figures}): {year} "
             "minus its year (field FECHAFIGURA of the SIU's planning list of {day}). {pg} municipalities have a Plan "
             "General, {ns} Normas Subsidiarias, {ds} a Delimitación de Suelo Urbano and {sp} none; half the "
             "instruments are from {med} or earlier. A year belongs to a municipality and is not averaged: the hex "
             "carries that of the municipality with most residents in it among those with a plan. Municipalities "
             "without a SIU map have an age too. {on_age}",
         ).format(figures=FIGURE_NAMES, year=str(year), day=date_text(date.fromisoformat(siu["plans_snapshot"])), pg=n_plans["plan_general"],
                  ns=n_plans["normas_subsidiarias"], ds=n_plans["delimitacion"], sp=n_plans["sin_planeamiento"],
                  med=str(int(median(p["year"] for p in siu["plans"].values() if p["year"]))), on_age=on_age),
         "values": age},
    ]


def municipal_areas(municipalities: list[dict]) -> dict[str, float]:
    """{code: km²} of SIANE's municipalities, measured like the SIU polygons (EPSG:3035)."""
    return {m["geoid"]: area_km2(m["rings"]) for m in municipalities}


def zoning_doc(siu: dict, vintage_text, pops: dict[str, int], areas: dict[str, float]) -> dict:
    """What the advisor's land classification section reads (docs/DATA_CONTRACTS.md)."""
    nation = group_shares(siu["nation"])
    by_prov: dict[str, Counter] = {}
    covered: dict[str, set] = {}
    for f in siu["features"]:
        by_prov.setdefault(f["code"][:2], Counter())[f["class"]] += f["area_km2"]
        covered.setdefault(f["code"][:2], set()).add(f["code"])
    of = Counter(code[:2] for code in siu["plans"])
    provinces = {}
    for p in sorted(of):
        km2 = group_shares(by_prov.get(p, {}))
        total = sum(km2.values())
        provinces[p] = {"shares": {g: round(v / total, 5) for g, v in km2.items()} if total else None,
                        "municipalities": len(covered.get(p, ())), "of": of[p]}
    codes = {f["code"] for f in siu["features"]}
    years = [p["year"] for p in siu["plans"].values() if p["year"]]
    decades = Counter(str(y // 10 * 10) for y in years)
    updated = sorted(int(m["updated"][:4]) for m in siu["municipalities"].values() if m["updated"])
    figures = Counter(p["figure"] for p in siu["plans"].values())
    total_pop = sum(pops.values())
    return {
        "version": 1, "vintage": vintage_text, "law": LAW,
        "classes": [{"id": g, **CLASSES[g], "share": round(nation[g] / 100, 5)} for g in GROUPS],
        "km2": siu["nation"]["km2"],
        "coverage": {"municipalities": len(codes), "of": len(siu["plans"]),
                     "population_share": round(sum(pops.get(c, 0) for c in codes) / total_pop, 4),
                     "area_share": round(sum(f["area_km2"] for f in siu["features"]) / sum(areas.values()), 4)},
        "provinces": provinces,
        "plans": {"figures": {k: figures[k] for k in ("plan_general", "normas_subsidiarias", "delimitacion",
                                                      "sin_planeamiento")},
                  "decades": dict(sorted(decades.items())), "median_year": int(median(years)),
                  "snapshot": siu["plans_snapshot"], "day": date_text(date.fromisoformat(siu["plans_snapshot"])),
                  "mismatch": plan_mismatch(siu)},
        "updated": {"first": updated[0], "median": int(median(updated)), "last": updated[-1]},
    }


def build() -> None:
    payload = load_interim_payload("siu_clases_suelo")
    padron = load_interim("ine_padron")
    pops = {code: m["pop"].get(str(padron["year"])) or 0 for code, m in padron["municipalities"].items()}
    doc = zoning_doc(payload["data"], vintage(payload["vintage"]), pops, municipal_areas(load_interim("siane")["municipalities"]))
    write_web(f"{FILE}.json", doc)
    c = doc["coverage"]
    print(f"    {FILE}.json: {c['municipalities']} of {c['of']} municipalities with a SIU map, "
          f"{c['population_share']:.1%} of residents, {c['area_share']:.1%} of the land")


def check(web_dir) -> list[tuple[str, str]]:
    """The three lenses exist with values in range and clasificacion_suelo.json adds up. Nothing on a map without
    them."""
    if active().id not in COUNTRIES:
        return []
    by_id = {l["id"]: l for l in json.loads((Path(web_dir) / "lenses.json").read_text())["lenses"]}
    if missing := [i for i in LENS_IDS if i not in by_id]:
        return [("FAIL", f"land classification lenses missing: {missing}")]
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_zoning)")]
    doc = json.loads(path.read_text())
    return check_doc(doc, by_id)


def check_doc(doc: dict, by_id: dict) -> list[tuple[str, str]]:
    out = []
    for lid in ("suelo_urbano", "suelo_urbanizable"):
        vals = [v for v in by_id[lid]["values"] if v is not None]
        bad = [v for v in vals if not 0 <= v <= 1]
        out.append(("FAIL", f"{lid}: {len(bad)} shares outside [0, 1], e.g. {bad[:5]}") if bad or not vals
                   else ("PASS", f"{lid}: {len(vals)} hexes with a share"))
    oldest = int(doc["plans"]["snapshot"][:4]) - OLDEST_PLAN
    ages = [v for v in by_id["plan_age"]["values"] if v is not None]
    bad = [v for v in ages if not 0 <= v <= oldest]
    out.append(("FAIL", f"plan_age: {len(bad)} ages below 0 or from before {OLDEST_PLAN}, e.g. {bad[:5]}")
               if bad or not ages else ("PASS", f"plan_age: {len(ages)} hexes with an age"))
    c, provs, plans = doc["coverage"], doc["provinces"], doc["plans"]
    sums = {
        "municipalities with a map": (sum(p["municipalities"] for p in provs.values()), c["municipalities"]),
        "municipalities": (sum(p["of"] for p in provs.values()), c["of"]),
        "planning instruments": (sum(plans["figures"].values()), c["of"]),
        "plan decades": (sum(plans["decades"].values()), c["of"] - plans["figures"]["sin_planeamiento"]),
        "classes (%)": (round(sum(k["share"] for k in doc["classes"]) * 100), 100),
        "plan mismatch, mapped municipalities": (plans["mismatch"]["of"], c["municipalities"]),
    }
    wrong = {k: v for k, v in sums.items() if v[0] != v[1]}
    m, u = plans["mismatch"], doc["updated"]
    if not 0 <= m["newer"] <= m["municipalities"] <= m["of"]:
        wrong["plan mismatch"] = (m["newer"], m["municipalities"], m["of"])
    if not u["first"] <= u["median"] <= u["last"] <= int(plans["snapshot"][:4]):
        wrong["SIU update years"] = (u["first"], u["median"], u["last"])
    if wrong or not 0 < c["population_share"] <= 1 or not 0 < c["area_share"] <= 1 or c["municipalities"] > c["of"]:
        out.append(("FAIL", f"{FILE}.json does not add up: {wrong or c}"))
    else:
        out.append(("PASS", f"{FILE}.json: {c['municipalities']} of {c['of']} municipalities with a map, "
                            f"{len(provs)} provinces"))
    shares = {k["id"]: k["share"] for k in doc["classes"]}
    drift = [lid for lid, g in (("suelo_urbano", "urbano"), ("suelo_urbanizable", "urbanizable"))
             if by_id[lid].get("national") != round(shares[g], 4)]
    out.append(("FAIL", f"Spain's figure of {drift} differs from {FILE}.json") if drift
               else ("PASS", "Spain's urban and zoned shares match the published row"))
    return out

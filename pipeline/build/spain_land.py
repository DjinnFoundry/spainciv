"""Land and property value from the Catastro (DECISIONS E145–E146, F90–F91).

* **Lenses** (`lenses()`, called by spain.py): the cadastral value of urban land per m² of urban land
  (`land_value`), the years since each municipality's last valuation (`ponencia_age`) and the cadastral value
  of rustic land per hectare (`rural_value`). A ratio is pooled over the hex's municipalities before dividing: each
  municipality adds its numerator and its denominator times the share of its residents the hex holds (p ÷ its
  population), and the hex value is Σ numerator ÷ Σ denominator. The age is a property of a municipality, so a hex
  takes the age of the municipality with most of its residents in it (the next one when that one has no single
  ponencia, as a merged municipality), not a mean.
* **suelo.json** (`build()`), for the Prosperity advisor: the Catastro pooled per province and for Spain, and the
  Ministry's price of urban land sold per province (the median of the last four quarters), which also covers the four
  foral provinces the Catastro leaves out. It holds only what the advisor reads.

The four foral territories keep their own cadastres: their hexes are null with `null_label`. The build fails when a
code drifts (a Catastro code that is neither in SIANE nor a known merger, or a common-regime municipality without a
row), and when a land hex is null for a reason other than the ones each lens states.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.catastro import FORAL_PROVINCES, MERGED
from ..sources.es.provinces import PROVINCES
from .lenses import COUNTY_LENSES

SOURCES = ["catastro_municipios"]  # what spain.py needs for the lenses
REQUIRES = ["_world", "siane", "ine_padron", "catastro_municipios", "mivau_precio_suelo"]
FILE = "suelo"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

AGE_MAX = 60  # check: no ponencia in force is older than this (the oldest are from the late 1980s)
FORAL = tr("Catastro foral, sin dato", "Foral cadastre, no data")
FORAL_NOTE = tr(
    " Álava, Gipuzkoa, Bizkaia y Navarra llevan su propio catastro y no están en la estadística de la Dirección "
    "General del Catastro: sus hexágonos no tienen dato.",
    " Álava, Gipuzkoa, Bizkaia and Navarra keep their own cadastres and are not in the Dirección General del "
    "Catastro's statistics: their hexes have no figure.")
POOLING = tr(
    " Un hexágono suma {what} de sus municipios, cada uno por la parte de sus residentes que cae en él, y divide.",
    " A hex adds up {what} of its municipalities, each by the share of its residents in the hex, and divides.")
TAX_VALUE = tr(
    "Es un valor fiscal, no un precio: las ponencias aprobadas desde 1993 lo fijan en la mitad del valor de mercado "
    "(coeficiente RM de 0,5, Orden de 14 de octubre de 1998, mantenido por la Orden EHA/1213/2005), la ley le impide "
    "superarlo (art. 23.2 del Texto Refundido de la Ley del Catastro) y después lo mueven los coeficientes anuales de "
    "los Presupuestos (art. 32).",
    "It is a tax value, not a price: ponencias approved since 1993 set it at half the market value (RM coefficient of "
    "0.5, Order of 14 October 1998, kept by Order EHA/1213/2005), the law forbids it to exceed it (art. 23.2 of the "
    "Consolidated Cadastre Act) and the annual Budget coefficients move it afterwards (art. 32).")


def is_foral(code: str) -> bool:
    return code[:2] in FORAL_PROVINCES


def ratio(rec: dict | None, num: str, den: str, scale: float = 1) -> tuple[float, float] | None:
    """(numerator, denominator) of a municipality, or None without both or with a zero numerator or denominator (a
    value of 0 has no place on a log scale and is no valuation)."""
    if not rec or not rec.get(num) or not rec.get(den):
        return None
    return rec[num] * scale, rec[den]


def pooled(parts_of: list, pops: list, weights: list, digits: int = 0) -> list:
    """Σ numerator ÷ Σ denominator over each hex's municipalities, each weighted by the share of its residents the
    hex holds; `parts_of[k]` is municipality k's (numerator, denominator) or None (it is then left out)."""
    out = []
    for parts in weights:
        num = den = 0.0
        for k, p in parts:
            if parts_of[k] is None or not pops[k] or p <= 0:
                continue
            frac = p / pops[k]
            num += parts_of[k][0] * frac
            den += parts_of[k][1] * frac
        out.append(round(num / den, digits) if den else None)
    return out


def largest_part(values: list, weights: list) -> list:
    """Per hex, the value of the municipality with most of its residents in it among those that have one."""
    out = []
    for parts in weights:
        held = [(p, values[k]) for k, p in parts if values[k] is not None and p > 0]
        out.append(max(held, key=lambda t: t[0])[1] if held else None)
    return out


def check_codes(catastro: dict, geoids: list[str]) -> None:
    """Fail on code drift: a Catastro municipality that is not on the map, or a common-regime one with no row."""
    known = set(geoids)
    unknown = sorted(set(catastro["municipalities"]) - known)
    if unknown:
        raise RuntimeError(f"catastro_municipios: codes not in SIANE {unknown[:10]} (a new merger? add it to MERGED)")
    missing = sorted(g for g in known if not is_foral(g) and g not in catastro["municipalities"])
    if missing:
        raise RuntimeError(f"catastro_municipios: no row for municipalities {missing[:10]} (a split or a new code?)")


def check_nulls(lens_id: str, values: list, weights: list, owner: list, excused) -> None:
    """Fail when a land hex is null although one of its municipalities is not `excused` (foral, or without the figure
    for a reason the lens states)."""
    bad = [c for c, v in enumerate(values)
           if v is None and owner[c] >= 0 and any(not excused(k) for k, p in weights[c] if p > 0)]
    if bad:
        raise RuntimeError(f"{lens_id}: {len(bad)} land hexes are null without a stated reason, e.g. cells {bad[:5]}")


def lenses(world: dict, weights: list, geoids: list[str], pops: list) -> list[dict]:
    """The three Catastro lenses, in the order the lens list shows them."""
    payload = load_interim_payload("catastro_municipios")
    cat = payload["data"]
    check_codes(cat, geoids)
    munis = cat["municipalities"]
    recs = [munis.get(g) for g in geoids]
    year, owner = cat["year"], world["owner"]
    when = tr("a 31 de diciembre de {y}", "as of 31 December {y}").format(y=str(year - 1))
    foral = [is_foral(g) for g in geoids]

    urban = [ratio(r, "land_value", "urban_m2") for r in recs]
    land = pooled(urban, pops, weights)
    check_nulls("land_value", land, weights, owner, lambda k: foral[k])
    t = cat_totals(munis.values())
    spain_ha = rustic_per_ha(munis.values())

    rustic = [ratio(r, "rustic_value", "rustic_ha") for r in recs]
    rural = pooled(rustic, pops, weights)
    no_rustic = sorted(g for g, r in zip(geoids, recs) if r and ratio(r, "rustic_value", "rustic_ha") is None)
    check_nulls("rural_value", rural, weights, owner, lambda k: foral[k] or rustic[k] is None)

    ages = [year - r["revision"] if r and r.get("revision") else None for r in recs]
    age = largest_part(ages, weights)
    check_nulls("ponencia_age", age, weights, owner, lambda k: ages[k] is None)
    revisions = [r["revision"] for r in munis.values() if r["revision"]]
    old = sum(1 for y in revisions if y <= 1990)
    fresh = sum(1 for y in revisions if y == year)

    home = COUNTY_LENSES["home"][1]
    # No drawn icon (web/js/icons.js stays as it is): the quick row and the lens list show the emoji.
    common = {"group": "prosperity", "icon": None, "higher_is": "neutral", "source": "catastro_municipios",
              "null_label": FORAL}
    return [
        {"id": "land_value", **common, "name": tr("Valor catastral del suelo", "Cadastral land value"), "emoji": "📐",
         "unit": tr("valor catastral del suelo urbano, €/m²", "cadastral value of urban land, €/m²"),
         "format": "eur", "per": "m²", "scale": "log", "ramp": home["ramp"],
         "note": tr("Valor fiscal, fechado por la ponencia de cada municipio: ábrelo junto a «Antigüedad del valor "
                    "catastral».",
                    "A tax value, dated by each municipality's ponencia: open it next to 'Age of the cadastral "
                    "valuation'."),
         "description": tr(
             "Valor catastral del suelo urbano por m² de suelo urbano: Σ valor del suelo ÷ Σ superficie urbana "
             "(Dirección General del Catastro, estadística municipal {year}, {when}; en España, {spain} €/m²). {tax} "
             "Cada municipio lo tiene fechado por su última ponencia de valores: uno valorado en 1990 sale más barato "
             "de lo que es. El suelo se valora por lo que se puede construir en él, así que los municipios densos "
             "salen altos (Mislata, Santa Coloma de Gramenet).{pool}{foral}",
             "Cadastral value of urban land per m² of urban land: Σ land value ÷ Σ urban area (Dirección General del "
             "Catastro, municipal statistics {year}, {when}; Spain: {spain} €/m²). {tax} Each municipality's is dated "
             "by its last ponencia de valores: one valued in 1990 looks cheaper than it is. Land is valued by what can "
             "be built on it, so dense towns rank high (Mislata, Santa Coloma de Gramenet).{pool}{foral}",
         ).format(year=str(year), when=when, spain=round(t["land_m2"]), tax=TAX_VALUE, foral=FORAL_NOTE,
                  pool=POOLING.format(what=tr("el valor del suelo y la superficie urbana",
                                              "the land value and the urban area"))),
         "values": land},
        {"id": "ponencia_age", **common, "name": tr("Antigüedad del valor catastral", "Age of the cadastral valuation"),
         "emoji": "🗓️", "unit": tr("años desde la última valoración catastral", "years since the last cadastral valuation"),
         "format": "years", "decimals": 0, "scale": "linear",
         "null_label": tr("Sin un año: catastro foral o municipio fusionado",
                          "No single year: foral cadastre or merged municipality"),
         "ramp": ["#0f2a1d", "#2c5d3a", "#6b8f3c", "#c6a74a", "#e07b3c", "#f4d6c0"],
         "description": tr(
             "Años desde la última valoración colectiva del municipio, la que fija sus valores catastrales con una "
             "ponencia de valores: {year} menos el «año de la última valoración», el año en que entraron en vigor "
             "los valores (campo ULT_REVISION, DetalleCampos.pdf; Dirección General del Catastro, estadística "
             "municipal {year}). {old} municipios tienen valores de 1990 o anteriores y {fresh} tienen valores "
             "nuevos desde {year}, de ponencias aprobadas antes; entre valoraciones, los valores solo se mueven con "
             "los coeficientes anuales. Un año es de un municipio, no se "
             "promedia: el hexágono lleva el del municipio con más residentes en él. Los dos municipios gallegos "
             "fusionados (Oza-Cesuras, Cerdedo-Cotobade) siguen con dos ponencias y no tienen un año.{foral}",
             "Years since the municipality's last general valuation, which sets its cadastral values through a "
             "ponencia de valores: {year} minus the 'year of the last valuation', the year the values took effect "
             "(field ULT_REVISION, DetalleCampos.pdf; Dirección General del Catastro, municipal statistics {year}). "
             "{old} municipalities have values from 1990 or earlier and {fresh} have new values from {year}, from "
             "ponencias approved earlier; between valuations, values move only with the annual coefficients. A year belongs to a municipality and is not "
             "averaged: the hex carries that of the municipality with most residents in it. The two merged Galician "
             "municipalities (Oza-Cesuras, Cerdedo-Cotobade) still have two ponencias and no single year.{foral}",
         ).format(year=str(year), old=old, fresh=fresh, foral=FORAL_NOTE),
         "values": age},
        {"id": "rural_value", **common, "group": "land", "name": tr("Valor de la tierra rústica", "Rustic land value"),
         "emoji": "🌾", "unit": tr("valor catastral del suelo rústico, €/ha", "cadastral value of rustic land, €/ha"),
         "format": "eur", "per": "ha", "scale": "log",
         "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
         "description": tr(
             "Valor catastral de los bienes rústicos por hectárea: Σ valor ÷ Σ superficie rústica (Dirección General "
             "del Catastro, estadística municipal {year}, {when}; en España, {spain} €/ha). No es un precio de venta: "
             "la ley aún no aplica a lo rústico la valoración general, y su valor capitaliza al 3 % las bases de la "
             "Contribución Territorial Rústica de 1989, calculadas con tipos por cultivo y aprovechamiento y "
             "actualizadas con los coeficientes anuales (apartado 1 de la disposición transitoria segunda del Texto "
             "Refundido de la Ley del Catastro). El apartado 2, en la redacción de la Ley 13/2015, valora de otra "
             "forma el suelo rústico clasificado como urbanizable en un sector delimitado sin ordenación detallada: "
             "con los módulos de valor del suelo urbano × 0,60 × el coeficiente de mercado de 0,5. Eso puede "
             "explicar que los municipios junto a una ciudad salgan tan altos sobre poca superficie rústica "
             "(Montmeló, Premià de Mar, Mislata). {none} municipios sin valor rústico se dejan fuera de la suma de su hexágono.{pool}{foral}",
             "Cadastral value of rustic property per hectare: Σ value ÷ Σ rustic area (Dirección General del "
             "Catastro, municipal statistics {year}, {when}; Spain: {spain} €/ha). It is not a sale price: the law "
             "does not yet apply the general valuation to rustic land, and its value capitalises at 3% the 1989 bases "
             "of the Contribución Territorial Rústica, computed with rates by crop and use and updated by the annual "
             "coefficients (paragraph 1 of the second transitional provision of the Consolidated Cadastre Act). "
             "Paragraph 2, as worded by Ley 13/2015, values rustic land classified as urbanizable in a delimited "
             "sector without detailed planning another way: with the urban land value modules × 0.60 × the market "
             "coefficient of 0.5. That can explain why municipalities next to a city come out so high on little rustic "
             "area (Montmeló, Premià de Mar, Mislata). {none} municipalities without a rustic value are left out of their "
             "hex's sum.{pool}{foral}",
         ).format(year=str(year), when=when, spain=round(spain_ha), none=len(no_rustic),
                  foral=FORAL_NOTE, pool=POOLING.format(what=tr("el valor y la superficie rústicos",
                                                                "the rustic value and area"))),
         "values": rural},
    ]


def cat_totals(recs) -> dict:
    """Catastro totals of a set of municipalities: urban cadastral value (€), urban properties, the land's share of the
    value and the land's value per m² of urban land."""
    recs = list(recs)

    def s(f):
        return sum(r[f] or 0 for r in recs)

    value, m2 = s("value"), s("urban_m2")
    return {"units": int(s("units")), "value": round(value),
            "land_share": round(s("land_value") / value, 4) if value else None,
            "land_m2": round(s("land_value") / m2, 2) if m2 else None}


def rustic_per_ha(recs) -> float | None:
    """Σ rustic value ÷ Σ rustic ha over the municipalities that have both."""
    rustic = [r for r in recs if r["rustic_value"] and r["rustic_ha"]]
    ha = sum(r["rustic_ha"] for r in rustic)
    return sum(r["rustic_value"] for r in rustic) / ha if ha else None


def suelo_doc(cat_payload: dict, mivau_payload: dict) -> dict:
    """What the advisor's Suelo section reads: Spain's totals and each province's land €/m² (null for the foral ones),
    and each province's MIVAU price and sales (null for Ceuta and Melilla)."""
    cat, mivau = cat_payload["data"], mivau_payload["data"]
    munis = cat["municipalities"]
    by_prov: dict[str, list] = {}
    for code, r in munis.items():
        by_prov.setdefault(code[:2], []).append(r)
    mivau_provs = mivau["provinces"]
    return {
        "year": cat["year"],
        "catastro": {"nation": cat_totals(munis.values()),
                     "provinces": {p: {"land_m2": cat_totals(by_prov[p])["land_m2"]} if p in by_prov else None
                                   for p in sorted(PROVINCES)}},
        "mivau": {"latest": mivau["latest"],
                  "provinces": {p: {"price4": m["price4"], "sales4": m["sales4"]} if (m := mivau_provs.get(p)) else None
                                for p in sorted(PROVINCES)}},
        "foral": list(FORAL_PROVINCES),
    }


def build() -> None:
    doc = suelo_doc(load_interim_payload("catastro_municipios"), load_interim_payload("mivau_precio_suelo"))
    check_codes(load_interim("catastro_municipios"), load_interim("_world")["counties"])
    write_web(f"{FILE}.json", doc)
    n = doc["catastro"]["nation"]
    print(f"    suelo.json: {n['units']} urban properties, {n['land_m2']} €/m² of urban land; "
          f"MIVAU {doc['mivau']['latest']}")


def check(web_dir) -> list[tuple[str, str]]:
    """The three lenses exist with values in range, and suelo.json has its shape. Nothing on a map without them."""
    if active().id not in COUNTRIES:
        return []
    out = []
    by_id = {l["id"]: l for l in json.loads((Path(web_dir) / "lenses.json").read_text())["lenses"]}
    missing = [i for i in ("land_value", "ponencia_age", "rural_value") if i not in by_id]
    if missing:
        return [("FAIL", f"Catastro lenses missing: {missing}")]
    for lid, lo, hi in (("land_value", 0, None), ("rural_value", 0, None), ("ponencia_age", 0, AGE_MAX)):
        vals = [v for v in by_id[lid]["values"] if v is not None]
        bad = [v for v in vals if (v <= lo if lid != "ponencia_age" else v < lo) or (hi is not None and v > hi)]
        out.append(("FAIL", f"{lid}: {len(bad)} values out of range, e.g. {bad[:5]}") if bad or not vals
                   else ("PASS", f"{lid}: {len(vals)} hexes with a value"))
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return out + [("NOTE", f"{FILE}.json not built (run: build spain_land --deps)")]
    doc = json.loads(path.read_text())
    keys = {"year", "catastro", "mivau", "foral"}
    if not keys <= doc.keys():
        return out + [("FAIL", f"{FILE}.json lacks {sorted(keys - doc.keys())}")]
    provs = doc["catastro"]["provinces"]
    wrong = [p for p, v in provs.items() if (v is None) != (p in doc["foral"])]
    priced = [p for p, v in doc["mivau"]["provinces"].items() if v and v["price4"]]
    if set(provs) != set(PROVINCES) or wrong or not doc["catastro"]["nation"]["land_m2"]:
        out.append(("FAIL", f"{FILE}.json catastro: provinces {len(provs)}, null where not foral or set where foral "
                            f"{wrong}"))
    else:
        out.append(("PASS", f"{FILE}.json: {len(provs) - len(doc['foral'])} provinces from the Catastro, "
                            f"{len(priced)} with a MIVAU land price"))
    return out

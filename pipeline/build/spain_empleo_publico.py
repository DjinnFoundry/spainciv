"""«Empleados públicos»: people working for the public administrations per 1,000 residents, by province (DECISIONS A264,
A265, E564-E567, F232, F233).

empleo_publico.json is a lazy file that only web/js/ext/empleoPublico (the lens, its views and its panel) and the
Economy advisor's «Empleados públicos» section read; nothing in lenses.json or world.json changes. The people come from
the public staff bulletin's microdata (sources/es/epsap.py), by the province where they work, in four groups of our
own (E566): the State, the communities and the local entities, each without the universities, and the universities
apart. The divisor is INE's resident population on the count's general date, 1 January (sources/es/ine_ecp.py). A
province's rate, total and by group, is

    people working there ÷ residents × 1,000

computed here, once, with one decimal; the browser shows them and draws the bars from them. Spain adds the provinces
and the staff abroad, who count in no province, over Spain's residents.

* **Views**: all the staff, the State, the community and the local entities. The universities have no view: the
  bulletin puts each one whole in one province (E564; the Universitat de València moved to Valencia, epsap.MOVED).
* **No local tier**: Ceuta and Melilla have no local staff in the bulletin (their autonomous cities count as a region),
  so their local rate is null, not 0, and stays out of that view's domain.
* **Domain**: each view's [p2, p98] of the provinces' rates rounded outward to two significant digits
  (lenses.percentile_domain); Ceuta and Melilla saturate.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from ..core.lang import Text, tr
from ..core.store import load_interim, load_interim_payload, read_web, write_web
from ..countries import active
from ..sources.es import epsap as E
from ..sources.es.ine_ecp import PAGE_URL as ECP_URL
from ..sources.es.provinces import PROVINCES
from .game_copy import share_words
from .lenses import percentile_domain
from .texts_es import date_text, month_year, vintage

STAFF = "epsap"
POPULATION = "ine_ecp_provincias"
SOURCES = [STAFF, POPULATION]
REQUIRES = SOURCES
FILE = "empleo_publico"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
PER = 1000
GROUPS = list(E.GROUPS)
VIEWS = ["todas", "estado", "comunidad", "local"]  # no universities view (E564)
NO_LOCAL = ("51", "52")  # Ceuta and Melilla: no local sector in the bulletin (Table 1.6 «-»)
TYPES = list(E.TYPES.values())
SIZE_KB = 40  # check() fails above this
LANGS = ("es", "en")

NOTES = {
    "workplace": tr(
        "Cada persona cuenta en la provincia donde trabaja, no donde vive; las universidades, en la provincia que les "
        "da el boletín. Los servicios centrales de los ministerios están en Madrid, y un hospital o una universidad "
        "atiende también a gente de otras provincias.",
        "Each person counts in the province where they work, not where they live; the universities, in the province "
        "the bulletin gives them. The ministries' head offices are in Madrid, and a hospital or a university also "
        "serves people from other provinces."),
    "universities": tr(
        "El boletín pone cada universidad pública entera en una sola provincia, también la que tiene campus en otras, "
        "y no dice con qué criterio: la del País Vasco está toda en Álava, y Bizkaia sale con cero; la de "
        "Castilla-La Mancha, en Toledo. {zero} provincias no tienen ninguna. Por eso las universidades no "
        "tienen vista en el mapa: suman en el total de su provincia y en su barra.",
        "The bulletin puts each public university whole in one province, including those with campuses in other "
        "provinces, and does not say on what basis: the University of the Basque Country is all in Álava, and Bizkaia "
        "shows zero; Castilla-La Mancha's is in Toledo. {zero} provinces have none. That is why the "
        "universities have no view on the map: they count in their province's total and in its bar."),
    "dates": tr(
        "El recuento es del {general}. Hay excepciones: la administración de la Generalitat de Cataluña cuenta a "
        "{cataluna}; las universidades, a {universities} (SIIU); las entidades locales y algunos organismos del "
        "Estado, a {tgss}, por su afiliación a la Seguridad Social.",
        "The count is as of {general}, with exceptions: the Catalan government's own administration counts on "
        "{cataluna}; the universities on {universities} (SIIU); the local entities and some State bodies on "
        "{tgss}, from their Social Security affiliation."),
    "scope": tr(
        "No cuentan los altos cargos ni los cargos electos, jueces y fiscales, el personal de los órganos "
        "constitucionales y sus equivalentes autonómicos, el del CNI, las empresas públicas, los consorcios y las "
        "fundaciones, el sector público instrumental de comunidades y entidades locales salvo sus organismos "
        "autónomos, ni el personal que no está en servicio activo.",
        "Senior officials and elected officials, judges and prosecutors, staff of the constitutional bodies and their "
        "regional equivalents, CNI staff, public companies, consortia and foundations, the instrumental public sector "
        "of the regions and local entities other than their autonomous bodies, and staff not in active service are "
        "left out."),
    "local_tgss": tr(
        "El personal de ayuntamientos, diputaciones, cabildos y consejos insulares se estima a partir de su afiliación "
        "a la Seguridad Social.",
        "The staff of town halls, provincial councils and island councils is estimated from their Social Security "
        "affiliation."),
    "ceuta_melilla": tr(
        "Ceuta y Melilla no tienen personal local en el boletín: sus ciudades autónomas cuentan como comunidad, y en "
        "la vista de ayuntamientos y diputaciones quedan sin cifra. Su total es alto sobre todo por el personal del "
        "Estado, Fuerzas Armadas incluidas.",
        "Ceuta and Melilla have no local staff in the bulletin: their autonomous cities count as a region, and the "
        "town halls and provincial councils view leaves them without a figure. Their total is high mostly because of "
        "State staff, the armed forces included."),
    "abroad": tr(
        "{abroad} personas del Estado trabajan fuera de España: cuentan en el total de España y en su cifra por cada "
        "mil habitantes, y en ninguna provincia.",
        "{abroad} State staff work outside Spain: they count in Spain's total and in its figure per thousand "
        "residents, and in no province."),
    "grouping": tr(
        "La agrupación es nuestra. El boletín reparte las universidades entre el Estado y las comunidades; aquí van "
        "aparte. «Estado» es el resto del sector público estatal, con las Fuerzas Armadas, la Guardia Civil y la "
        "Policía Nacional; «Comunidad», el resto del autonómico; «Ayuntamientos y diputaciones», el local. Los cuatro "
        "grupos suman el total del boletín.",
        "The grouping is ours. The bulletin splits the universities between the State and the regions; here they go "
        "apart. «State» is the rest of the State's public sector, with the armed forces, the Guardia Civil and the "
        "Policía Nacional; «Region», the rest of the regional sector; «Town halls and provincial councils», the local "
        "one. The four groups add up to the bulletin's total."),
    "denominator": tr(
        "El divisor es la población residente el {date} de la Estadística Continua de Población del INE ({label}), la "
        "fecha general del recuento.",
        "The divisor is the resident population on {date} from INE's Estadística Continua de Población ({label}), "
        "the count's general date."),
    "no_judgement": tr(
        "La estadística cuenta personas; no dice cuántas harían falta en cada sitio.",
        "The statistic counts people; it does not say how many each place would need."),
}
# The sentence for each university the map moves (epsap.MOVED); check() fails on a correction without one.
MOVED_TEXT = {"VALÈNCIA (ESTUDI GENERAL)": tr(
    "El boletín pone la Universitat de València ({people} personas) en Alicante, donde no tiene campus; aquí cuenta "
    "en Valencia, donde están todos los suyos, y por eso Alicante y Valencia no dan la cifra de la tabla 1.6 del "
    "boletín.",
    "The bulletin puts the Universitat de València ({people} people) in Alicante, where it has no campus; here it "
    "counts in Valencia, where all of its campuses are, so Alicante and Valencia differ from the bulletin's Table "
    "1.6.")}
STAGES = {"Definitivo": tr("dato definitivo", "final figure"), "Provisional": tr("dato provisional", "provisional figure")}
CREDIT = tr(
    "{credit}. «{bulletin}», {edition}; microdatos actualizados el {zip}, boletín en PDF el {pdf}.",
    "«{credit}» (source of the data). «{bulletin}», {edition}; microdata updated on {zip}, PDF bulletin on {pdf}.")


def rate(n: int, pop: int) -> float:
    return round(n / pop * PER, 1)


def entry(counts: dict, pop: int, code: str = "ES") -> dict:
    """A province's (or Spain's) block: its residents, people, rate, groups, rates by group (local null without a local
    tier), functions and types."""
    total = sum(counts["groups"].values())
    rates = {g: rate(counts["groups"][g], pop) for g in GROUPS}
    if code in NO_LOCAL:
        rates["local"] = None
    return {"pop": pop, "total": total, "rate": rate(total, pop), "groups": dict(counts["groups"]), "rates": rates,
            "functions": dict(counts["functions"]), "types": dict(counts["types"])}


def add(blocks: list[dict]) -> dict:
    out = {k: {} for k in ("groups", "functions", "types")}
    for b in blocks:
        for k in out:
            for key, v in b[k].items():
                out[k][key] = out[k].get(key, 0) + v
    return out


def view_values(provinces: dict, view: str) -> list[float]:
    values = (p["rate"] if view == "todas" else p["rates"][view] for p in provinces.values())
    return [v for v in values if v is not None]


def compute(staff: dict, population: dict) -> dict:
    """Everything empleo_publico.json holds but its texts. Fails when the population is not of the bulletin's 1
    January or when Spain is not the bulletin's total."""
    year = int(staff["edition"][:4])
    if population["date"] != f"{year}-01-01":
        raise ValueError(f"{POPULATION}: population of {population['date']}, the bulletin counts on {year}-01-01")
    codes = sorted(PROVINCES)
    if sorted(staff["provinces"]) != codes or sorted(population["provinces"]) != codes:
        raise ValueError(f"{FILE}: the sources do not have the 52 provinces")
    if any(staff["provinces"][c]["groups"]["local"] for c in NO_LOCAL):
        raise ValueError(f"{FILE}: {NO_LOCAL} have local staff now; NO_LOCAL is out of date")
    provinces = {c: entry(staff["provinces"][c], population["provinces"][c], c) for c in codes}
    spain = entry(add([*staff["provinces"].values(), staff["abroad"]]), population["spain"])
    if spain["total"] != staff["published"]["total"]:
        raise ValueError(f"{FILE}: Spain is {spain['total']}, the bulletin's total {staff['published']['total']}")
    domain = {}
    for v in VIEWS:
        d = percentile_domain(view_values(provinces, v), log=False)
        if not d or not d[0] < d[1]:
            raise ValueError(f"{FILE}: no domain for the view {v} ({d})")
        domain[v] = d
    return {
        "edition": staff["edition"], "updated": staff["updated"], "dates": staff["dates"],
        "population": {"date": population["date"], "label": population["label"]},
        "groups": GROUPS, "functions": E.FUNCTIONS, "types": TYPES,
        "provinces": provinces, "spain": spain, "abroad": sum(staff["abroad"]["groups"].values()),
        "views": VIEWS, "domain": domain,
        "universities_by_province": {c: p["groups"]["universidades"] for c, p in provinces.items()
                                     if p["groups"]["universidades"]},
        "corrections": staff["corrections"],
    }


def notes(computed: dict) -> dict:
    d = {k: date_text(date.fromisoformat(v)) for k, v in computed["dates"].items()}
    pop = computed["population"]
    zero = sum(1 for p in computed["provinces"].values() if not p["groups"]["universidades"])
    out = dict(NOTES)
    moved = [MOVED_TEXT[c["university"]].format(people=c["people"]) for c in computed["corrections"]]
    base = NOTES["universities"].format(zero=zero)
    out["universities"] = Text(**{lang: " ".join([base[lang], *(m[lang] for m in moved)]) for lang in LANGS})
    out["dates"] = NOTES["dates"].format(general=d["general"], cataluna=d["cataluna_ccaa"],
                                         universities=d["universities"], tgss=d["tgss"])
    out["abroad"] = NOTES["abroad"].format(abroad=computed["abroad"])
    out["denominator"] = NOTES["denominator"].format(date=date_text(date.fromisoformat(pop["date"])),
                                                     label=STAGES.get(pop["label"], tr(pop["label"], pop["label"])))
    return out


def shares(spain: dict) -> dict:
    """Each group's share of Spain's staff as people say it (game_copy.share_words: «cerca del 57 %», «más o menos
    una de cada seis»), for the panel's sentence."""
    return {g: Text(**{lang: share_words(n / spain["total"], lang) for lang in LANGS})
            for g, n in spain["groups"].items() if n}


def doc(staff_payload: dict, population_payload: dict) -> dict:
    """empleo_publico.json (docs/DATA_CONTRACTS.md)."""
    staff, population = staff_payload["data"], population_payload["data"]
    computed = compute(staff, population)
    v1, v2 = vintage(staff_payload["vintage"]), vintage(population_payload["vintage"])
    y, m = map(int, staff["edition"].split("-"))
    zip_day, pdf_day = (date_text(date.fromisoformat(staff["updated"][k])) for k in ("zip", "pdf"))
    return {
        "version": 1, "sources": SOURCES,
        "vintage": tr(f"Personal: {v1['es']}. Habitantes: {v2['es']}.", f"Staff: {v1['en']}. Residents: {v2['en']}."),
        **computed,
        "share_words": shares(computed["spain"]),
        "notes": notes(computed),
        "credit": CREDIT.format(credit=staff["credit"], bulletin=E.BULLETIN, edition=month_year(y, m), zip=zip_day,
                                pdf=pdf_day),
        "links": {**staff["links"], "ecp": ECP_URL},
    }


def build() -> None:
    out = doc(load_interim_payload(STAFF), load_interim_payload(POPULATION))
    write_web(f"{FILE}.json", out)
    print(f"    {FILE}.json: Spain {out['spain']['total']} people, {out['spain']['rate']} per 1,000; "
          f"domains {out['domain']}")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """empleo_publico.json against its own invariants and the bulletin's Table 1.6 (A265). Nothing on another map."""
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_empleo_publico)")]
    try:
        staff = load_interim(STAFF)
    except FileNotFoundError as e:
        return [("FAIL", f"{FILE}: {e}")]
    return check_doc(read_web(web_dir, f"{FILE}.json", LANGS), staff["published"], staff["table_1_6"],
                     path.stat().st_size)


def _block_problems(code: str, b: dict) -> list[str]:
    bad = []
    groups, functions, types = b.get("groups", {}), b.get("functions", {}), b.get("types", {})
    rates = dict(b.get("rates", {}))
    if code in NO_LOCAL:
        if rates.get("local", 0) is not None or groups.get("local"):
            bad.append(f"{code}: no local tier, its local rate must be null")
        rates.pop("local", None)
    values = [b.get("pop", 0), b.get("total", 0), b.get("rate", 0), *groups.values(), *functions.values(),
              *types.values(), *rates.values()]
    if any(not isinstance(v, (int, float)) or v < 0 for v in values):
        bad.append(f"{code}: a negative or missing value")
        return bad
    if b.get("pop", 0) <= 0:
        return bad + [f"{code}: no residents"]
    if sorted(groups) != sorted(GROUPS) or sum(groups.values()) != b["total"]:
        bad.append(f"{code}: groups {groups} do not add up to {b['total']}")
    for g, fs in E.FUNCTIONS.items():
        if sum(functions.get(f, 0) for f in fs) != groups.get(g):
            bad.append(f"{code}: the functions of {g} do not add up to it")
    if sorted(types) != sorted(TYPES) or sum(types.values()) != b["total"]:
        bad.append(f"{code}: types {types} do not add up to {b['total']}")
    if sorted(b.get("rates", {})) != sorted(GROUPS):
        bad.append(f"{code}: rates {sorted(b.get('rates', {}))}, not the four groups")
    off = abs(b["rate"] - b["total"] / b["pop"] * PER) > 0.05 + 1e-9 or any(
        abs(rates.get(g, -1) - groups.get(g, 0) / b["pop"] * PER) > 0.05 + 1e-9 for g in rates)
    if off:
        bad.append(f"{code}: a rate is not people ÷ residents × 1000")
    return bad


def check_doc(d: dict, published: dict, table: dict, size: int = 0) -> list[tuple[str, str]]:
    """d is the file with its texts as lang.Text (store.read_web with both languages); `table` each province's total
    in the bulletin's Table 1.6 (epsap's interim)."""
    bad = []
    provs = d.get("provinces", {})
    if sorted(provs) != sorted(PROVINCES):
        bad.append(f"{len(provs)} provinces, not the 52")
    spain = d.get("spain", {})
    for code, b in [*provs.items(), ("ES", spain)]:
        bad += _block_problems(code, b)
    if not bad:
        if (s := sum(p["total"] for p in provs.values()) + d.get("abroad", -1)) != spain["total"]:
            bad.append(f"the provinces and abroad add up to {s}, Spain {spain['total']}")
        if (s := sum(p["pop"] for p in provs.values())) != spain["pop"]:
            bad.append(f"the provinces' residents add up to {s}, Spain {spain['pop']}")
        g = spain["groups"]
        if spain["total"] != published["total"] or g["local"] != published["local"] or \
                g["estado"] + g["comunidad"] + g["universidades"] != published["estado"] + published["comunidad"]:
            bad.append(f"Spain {g} is not the bulletin's {published}")
        expected = dict(table)
        for c in d.get("corrections", []):
            if c.get("university") not in MOVED_TEXT:
                bad.append(f"a correction without its note: {c}")
                continue
            expected[c["from"]] -= c["people"]
            expected[c["to"]] += c["people"]
        off = {code: (p["total"], expected.get(code)) for code, p in provs.items()
               if p["total"] != expected.get(code)}
        if off:
            bad.append(f"provinces off the bulletin's Table 1.6 beyond the corrections: {off}")
    for v in VIEWS:
        dom = d.get("domain", {}).get(v)
        if not dom or len(dom) != 2 or not dom[0] < dom[1]:
            bad.append(f"domain of {v}: {dom}")
    if d.get("views") != VIEWS:
        bad.append(f"views {d.get('views')}")
    for k in NOTES:
        n = d.get("notes", {}).get(k)
        if not isinstance(n, Text) or any(not n.get(lang) for lang in LANGS):
            bad.append(f"note {k} missing in a language")
    if not isinstance(d.get("credit"), Text) or E.CREDIT not in d["credit"].get("es", "") \
            or E.CREDIT not in d["credit"].get("en", ""):
        bad.append("the credit line the licence asks for is missing")
    if size > SIZE_KB * 1000:
        bad.append(f"{size / 1e3:.0f} kB, over the budget of {SIZE_KB} kB")
    if bad:
        return [("FAIL", f"{FILE}: {m}") for m in bad]
    return [("NOTE", f"{FILE}.json: {size / 1e3:.0f} kB"),
            ("PASS", f"{FILE}: 52 provinces; Spain {spain['total']} people, {spain['rate']} per 1,000 residents; "
                     f"{d['abroad']} abroad")]

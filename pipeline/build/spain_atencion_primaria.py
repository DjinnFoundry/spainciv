"""«El médico que viene»: whether each municipality has a centro de salud, only a consultorio or no centre in the
Ministerio de Sanidad's catalogue of primary care (sources/es/sanidad.py CentrosAtencionPrimaria; DECISIONS
A373-A375, E683-E685, F291).

One lens, `atencion_primaria`, in the group «Vida diaria» right after «Urgencias» (`AFTER`). It is categorical: a
municipality with a centro de salud (`centro_salud`), with only consultorios (`consultorio`), or with neither
(`ninguno`); a map municipality the catalogue neither lists nor can be given centres by the split-municipality rule
(`reassign`) has no category. A hex takes the category of most of its residents: each municipality counts with the
Padrón residents the map puts on the hex (the weights every municipal lens uses), and a tie goes to the lower index.

A consultorio depends on the centro de salud of its basic health zone (RD 1277/2003). The catalogue gives each centre
its zone; a zone named «Localidad adscrita a la ZONA BÁSICA: X» is attached to the zone named X (sanidad.adscribed).
The tooltip line of a consultorio-only municipality names the municipalities of its zones' centros de salud and the
straight-line distance between SIANE municipal capitals to the nearest one: a convention of this map, never a road.
The walker (web/js/ext/medico) draws those straight lines on hover; its data, FILE, aligned with the tooltip lines of
PLACES, loads only when the lens opens.

spain.py calls `lens()`, inserts the lens after AFTER and writes FILES; SOURCES go into its REQUIRES. `check()` tests
the built files.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from ..core.geo import flat_km
from ..core.lang import Num, Text, and_list, tr
from ..core.store import interim_dir, load_interim, load_interim_payload, web_dir as store_web_dir
from ..countries import active
from ..sources.es import sanidad
from ..sources.es.names import title_es
from . import game_copy, lens_files
from .lenses import places_file
from .spain_crime import hex_units
from .spain_daily import share_text
from .spain_hacienda import _units, percentile

SOURCE = "sanidad_atencion_primaria"
SOURCES = [SOURCE, "siane", "ine_padron"]
LENS = "atencion_primaria"
AFTER = "urgent_care"  # the lens goes right after «Urgencias»
PLACES = "atencion_primaria_lineas"  # the tooltip lines (places_from)
FILE = "atencion_primaria"  # the walker's capitals and links, aligned with PLACES's names
FILES = [PLACES, FILE]
CS, CONSULTORIO, NONE = 0, 1, 2
# (id, name, colour): teal, ochre and brick, apart from the hospital lenses' ramp and told apart with colour blindness.
CATEGORIES = [
    ("centro_salud", tr("Con centro de salud", "Has a health centre"), "#1f6f78"),
    ("consultorio", tr("Solo consultorio local", "Local clinic only"), "#d9a441"),
    ("ninguno", tr("Ningún centro en el catálogo", "No centre in the catalogue"), "#9a4a3c"),
]
KEYS = [c[0] for c in CATEGORIES]
NAMED = 3  # a line names at most this many municipalities with a centro de salud, then «y N más»
WARN_KM = 60  # check WARNs on a straight line longer than this (today's longest is under it)
NONE_NAMED = 5  # check NOTEs the most populous municipalities with no centre, for a person to review
KM_DIGITS = 1
LONE_I = re.compile(r"(?<![^\W\d_] )\bi\b|\bi\b(?! [^\W\d_])")
CODE_WORD = re.compile(r"[^\W\d_]{3,}")  # a zone name with no such word is a code
ARTICLES = {"el", "la", "los", "las", "l", "lo", "els", "les", "es", "sa", "ses", "o", "a", "os", "as"}

NAME = tr("El médico que viene", "The visiting doctor")
NULL_LABEL = tr("El catálogo de {y} no tiene este municipio", "The {y} catalogue does not have this municipality")


def place_key(name: str) -> str:
    """A place name folded (sanidad.fold) and without a leading or trailing article: «Rebollar (El)», «El Rebollar»
    and «REBOLLAR» give the same key."""
    words = sanidad.fold(name).split()
    while len(words) > 1 and words[0] in ARTICLES:
        words = words[1:]
    while len(words) > 1 and words[-1] in ARTICLES:
        words = words[:-1]
    return " ".join(words)


def reassign(centres: list[dict], listed: dict[str, str], names: dict[str, str]) -> tuple[list[dict], dict]:
    """The split-municipality rule (F291): a map municipality (`names`, code → name) that the catalogue's municipality
    list (`listed`) lacks takes the centres coded to another municipality of its province whose locality is its name
    (place_key). Returns (the centres, {code: the codes it took centres from})."""
    keys = {code: place_key(name) for code, name in names.items() if code not in listed}
    by_key = {(code[:2], k): code for code, k in keys.items()}
    out, moved = [], {}
    for c in centres:
        to = by_key.get((c["municipality"][:2], place_key(c["locality"])))
        if to and to != c["municipality"]:
            moved.setdefault(to, set()).add(c["municipality"])
            c = {**c, "municipality": to}
        out.append(c)
    return out, {k: sorted(v) for k, v in moved.items()}


def categories(centres: list[dict], listed: dict[str, str], geoids: list[str]) -> dict[str, int | None]:
    """{code: CS, CONSULTORIO, NONE or None} of each map municipality: a centro de salud, only consultorios, listed
    with no centre, or neither listed nor given a centre."""
    kinds: dict[str, set] = {}
    for c in centres:
        kinds.setdefault(c["municipality"], set()).add(c["type"])
    out = {}
    for g in geoids:
        k = kinds.get(g, set())
        out[g] = CS if sanidad.HEALTH_CENTRE in k else CONSULTORIO if k else NONE if g in listed else None
    return out


def dependency(centres: list[dict], zones: dict[str, dict]) -> dict[str, dict]:
    """For each municipality with consultorios and no centro de salud: {zones: its zones (each attached zone replaced
    by its target), cs: {municipality: centros de salud} over the union of those zones}."""
    target = lambda z: zones[z]["target"]
    cs_by_zone: dict[str, Counter] = {}
    for c in centres:
        if c["type"] == sanidad.HEALTH_CENTRE:
            cs_by_zone.setdefault(target(c["zone"]), Counter())[c["municipality"]] += 1
    with_cs = {c["municipality"] for c in centres if c["type"] == sanidad.HEALTH_CENTRE}
    of: dict[str, set] = {}
    for c in centres:
        if c["municipality"] not in with_cs:
            of.setdefault(c["municipality"], set()).add(target(c["zone"]))
    out = {}
    for m, zs in of.items():
        cs = Counter()
        for z in zs:
            cs.update(cs_by_zone.get(z, {}))
        out[m] = {"zones": sorted(zs), "cs": dict(cs)}
    return out


def straight_km(centre: dict[str, tuple], a: str, b: str) -> float:
    """km in a straight line between the SIANE capitals of municipalities a and b."""
    return flat_km(centre[a], centre[b])


def zone_name(name: str) -> str:
    """A zone's name title-cased (title_es), or as published when it is only a code («D - 08 ZB - 04»: no word of
    three letters or more)."""
    plain = " ".join(name.split())
    if not CODE_WORD.search(plain):
        return plain
    # title_es reads a lone «i» between two words as the Catalan «and»; anywhere else it is a numeral («Plasencia I -
    # Luis de Toro»)
    return LONE_I.sub("I", title_es(plain))


def record(code: str, kind: int | None, counts: Counter, dep: dict | None, zones: dict, names: dict[str, str],
           centre: dict[str, tuple]) -> dict:
    """What a municipality's tooltip line says: its kind, its centros de salud and consultorios, and, when it has only
    consultorios, its zones' names and [(municipality name, centros de salud, km)] nearest first."""
    out = {"kind": kind, "cs": counts.get(sanidad.HEALTH_CENTRE, 0), "consultorios": counts.get(sanidad.CONSULTORIO, 0)}
    if kind == CONSULTORIO and dep is not None:
        out["zones"] = [zone_name(zones[z]["name"]) for z in dep["zones"]]
        out["to"] = sorted(((m, names[m], n, straight_km(centre, code, m)) for m, n in dep["cs"].items()),
                           key=lambda t: (t[3], t[0]))
    return out


def _names(items: list[str]) -> Text:
    """At most NAMED names joined, then «y N más» / «and N more»."""
    if len(items) <= NAMED:
        return and_list(items)
    head = Text(**{lang: ", ".join(items[:NAMED]) for lang in ("es", "en")})
    return head + tr(" y {n} más", " and {n} more").format(n=str(len(items) - NAMED))


def _km(km: float) -> Text:
    """«a 12 km en línea recta»; «a menos de 1 km» below half a kilometre (SIANE puts some capitals on one point)."""
    if km < 0.5:
        return tr("a menos de 1 km en línea recta", "under 1 km in a straight line")
    return tr("a {k} km en línea recta", "{k} km in a straight line").format(k=round(km))


def line(name: str, r: dict | None, year: int) -> Text:
    """The tooltip line of a municipality (record `r`; None or kind None: not in the catalogue of `year`)."""
    kind = None if r is None else r["kind"]
    if kind is None:
        return tr("{m}: el catálogo de {y} no tiene este municipio",
                  "{m}: the {y} catalogue does not have this municipality").format(m=name, y=str(year))
    if kind == NONE:
        return tr("{m}: el catálogo no registra ningún centro en el municipio",
                  "{m}: the catalogue lists no centre in the municipality").format(m=name)
    if kind == CS:
        head = (tr("{m}: centro de salud", "{m}: health centre") if r["cs"] == 1 else
                tr("{m}: {n} centros de salud", "{m}: {n} health centres")).format(m=name, n=str(r["cs"]))
        c = r["consultorios"]
        if not c:
            return head
        return head + (tr(" y un consultorio", " and a local clinic") if c == 1 else
                       tr(" y {n} consultorios", " and {n} local clinics").format(n=str(c)))
    zones, to = r.get("zones", []), r.get("to", [])
    zone_list = and_list(zones)
    head = tr("{m}: consultorio local", "{m}: local clinic").format(m=name)
    if not to:
        return head + (tr(" · su zona básica, {z}, no tiene centro de salud en el catálogo",
                          " · its basic health zone, {z}, has no health centre in the catalogue") if len(zones) == 1
                       else tr(" · sus zonas básicas, {z}, no tienen centro de salud en el catálogo",
                               " · its basic health zones, {z}, have no health centre in the catalogue")).format(
            z=zone_list)
    zone_text = (tr("zona básica {z}", "basic health zone {z}") if len(zones) == 1 else
                 tr("zonas básicas {z}", "basic health zones {z}")).format(z=zone_list)
    if len(to) == 1:
        _, where, n, km = to[0]
        return head + (tr(" · su centro de salud está en {w} ({z}), {k}", " · its health centre is in {w} ({z}), {k}")
                       if n == 1 else
                       tr(" · sus centros de salud están en {w} ({z}), {k}",
                          " · its health centres are in {w} ({z}), {k}")).format(w=where, z=zone_text, k=_km(km))
    return head + tr(" · {z}, con centros de salud en {w}; el más cercano, {k}",
                     " · {z}, with health centres in {w}; the nearest, {k}").format(
        z=zone_text, w=_names([t[1] for t in to]), k=_km(to[0][3]))


def hex_values(kind: list, weights: list) -> list:
    """Per hex, the category of most of its residents: each municipality (kind aligned with world["counties"]) counts
    with the people the map puts on the hex; a tie goes to the lower index; None when no municipality has one."""
    out = []
    for parts in weights:
        people: Counter = Counter()
        for m, p in parts:
            if kind[m] is not None and p > 0:
                people[kind[m]] += p
        out.append(min(people, key=lambda k: (-people[k], k)) if people else None)
    return out


def figures(cat: dict[str, int | None], pops: dict[str, int], centres: list[dict], zones: dict, recs: dict,
            names: dict[str, str], year: int) -> dict:
    """The lens's `stats`: municipalities and residents per category (and without data), centres, zones by how many
    centros de salud they have, the consultorio-only municipalities by how many municipalities with a centro de salud
    their zones have, and their straight-line km to the nearest."""
    groups = {key: [g for g, k in cat.items() if k == i] for i, key in enumerate(KEYS)}
    groups["sin_dato"] = [g for g, k in cat.items() if k is None]
    cs_zone = Counter(zones[c["zone"]]["target"] for c in centres if c["type"] == sanidad.HEALTH_CENTRE)
    used = {zones[c["zone"]]["target"] for c in centres}
    deps = [r for r in recs.values() if r["kind"] == CONSULTORIO and "to" in r]
    kms = sorted(r["to"][0][3] for r in deps if r["to"])
    nones = sorted(groups["ninguno"], key=lambda g: (-pops.get(g, 0), g))[:NONE_NAMED]
    return {
        "municipalities": {k: len(v) for k, v in groups.items()},
        "residents": {k: sum(pops.get(g, 0) for g in v) for k, v in groups.items()},
        "padron_year": year,
        "centres": {"cs": sum(1 for c in centres if c["type"] == sanidad.HEALTH_CENTRE),
                    "consultorio": sum(1 for c in centres if c["type"] == sanidad.CONSULTORIO)},
        "zones": {"one_cs": sum(1 for z in used if cs_zone[z] == 1), "several_cs": sum(1 for z in used if cs_zone[z] > 1),
                  "no_cs": sum(1 for z in used if cs_zone[z] == 0),
                  "adscribed": sum(1 for i, z in zones.items() if z["target"] != i)},
        "dependency": {"one": sum(1 for r in deps if len(r["to"]) == 1),
                       "several": sum(1 for r in deps if len(r["to"]) > 1),
                       "zone_without_cs": sum(1 for r in deps if not r["to"])},
        "km": {"median": round(percentile(kms, 0.5), KM_DIGITS), "p90": round(percentile(kms, 0.9), KM_DIGITS),
               "max": round(kms[-1], KM_DIGITS)} if kms else None,
        "largest_none": [[names[g], pops.get(g, 0)] for g in nones],
    }


# ------------------------------------------------------------------ texts


def share_of(p: float, noun: Text) -> Text:
    """A share of a plural noun in game voice (game_copy.share_words), capitalised to open a sentence: «Más o menos uno
    de cada cuatro municipios», «Más del 74 % de los municipios» / "Roughly one in four municipalities", "Over 74% of
    municipalities"."""
    def one(lang: str) -> str:
        w = game_copy.share_words(p, lang, feminine=False)
        if not re.search(r"\bcada\b|\bone in\b", w):
            w += " de los" if lang == "es" else " of"
        return f"{w[:1].upper()}{w[1:]} {noun[lang]}"
    return Text(es=one("es"), en=one("en"))


def note(stats: dict) -> Text:
    """The legend's note in game voice (A128, A129): one rounded figure per sentence (game_copy)."""
    m, r = stats["municipalities"], stats["residents"]
    p_cs = m["centro_salud"] / sum(m[k] for k in KEYS)
    rest = m["consultorio"] / (m["consultorio"] + m["ninguno"])
    p_res = r["consultorio"] / sum(r[k] for k in KEYS)
    most = tr("casi todos los demás", "almost all the others") if rest >= 0.9 else \
        tr("la mayoría de los demás", "most of the others")
    parts = [
        tr("{p} tiene centro de salud; {most} tienen solo un consultorio, que depende del centro de salud de su zona "
           "básica.",
           "{p} has a health centre; {most} have only a local clinic, which depends on the health centre of its basic "
           "health zone.").format(p=share_of(p_cs, tr("municipios", "municipalities")), most=most),
        tr("En los municipios con solo consultorio vive {p}.",
           "{p} live in the municipalities with only a local clinic.").format(
            p=share_of(p_res, tr("residentes", "residents")).map(lambda t, lang: t[:1].lower() + t[1:]
                                                                    if lang == "es" else t)),
    ]
    if stats["km"]:
        parts.append(tr("Para la mitad de ellos, el centro de salud más cercano está a menos de {k} km en línea recta.",
                        "For half of them, the nearest health centre is under {k} km away in a straight line.").format(
            k=math.ceil(stats["km"]["median"])))
    parts += [
        tr("El catálogo no trae horarios: no dice cuántos días pasa consulta el médico en cada consultorio.",
           "The catalogue has no opening hours: it does not say how many days the doctor sees patients at each "
           "local clinic."),
        tr("Cada comunidad decide qué centro es consultorio según su papel en la zona, y algunos abren todos los días.",
           "Each region decides which centre is a local clinic by its role in the zone, and some open every day."),
        tr("Pasa el ratón por un hexágono, o tócalo, para ver la línea hasta su centro de salud.",
           "Hover over a hex, or tap it, to see the line to its health centre."),
    ]
    return Text(**{lang: " ".join(p[lang] for p in parts) for lang in ("es", "en")})


def description(stats: dict, year: int, updated: str, moved: dict[str, list[str]]) -> Text:
    """The lens's fold: the exact figures, the definitions, the hex rule, the dependency rule, the straight-line
    convention and the catalogue's edition `year` and `updated` date ("05-02-2026", the date its legal notice asks to
    cite). `moved`: {municipality name: the names of the municipalities whose centres it took} (reassign)."""
    m, r, c, z, d, km = (stats[k] for k in ("municipalities", "residents", "centres", "zones", "dependency", "km"))
    total = sum(r[k] for k in (*KEYS, "sin_dato"))
    share = {k: share_text(r[k] / total, 1) for k in r}
    parts = [tr(
        "Lo que tiene cada municipio, un centro de salud, solo consultorios locales o ningún centro, según el "
        "Catálogo de Centros de Atención Primaria {y} del Ministerio de Sanidad (actualizado el {d}). Según el Ministerio, en torno a un centro "
        "cabecera, el centro de salud, se coordinan las actividades con el resto de centros, los consultorios, de su "
        "zona básica de salud; las dos clases de centro son las del Real Decreto 1277/2003.",
        "What each municipality has, a health centre (centro de salud), only local clinics (consultorios) or no "
        "centre, according to the catalogue of primary care centres of the Ministerio de Sanidad, {y} edition "
        "(updated {d}). In the Ministry's "
        "words, activities are coordinated around a head centre, the health centre, with the other centres, the "
        "local clinics, of its basic health zone; the two kinds of centre are those of Real Decreto 1277/2003.").format(
        y=str(year), d=updated),
        tr("El catálogo tiene {cs} centros de salud y {co} consultorios. De los {n} municipios del mapa, {a} tienen "
           "centro de salud ({ra} residentes, {pa}), {b} solo consultorio ({rb}, {pb}) y {e} ningún centro en el "
           "catálogo ({re}, {pe}); residentes del Padrón de 1 de enero de {y}.",
           "The catalogue has {cs} health centres and {co} local clinics. Of the map's {n} municipalities, {a} have a "
           "health centre ({ra} residents, {pa}), {b} only a local clinic ({rb}, {pb}) and {e} no centre in the "
           "catalogue ({re}, {pe}); residents from the Padrón of 1 January {y}.").format(
            cs=c["cs"], co=c["consultorio"], n=sum(m.values()), a=m["centro_salud"], ra=r["centro_salud"],
            pa=share["centro_salud"], b=m["consultorio"], rb=r["consultorio"], pb=share["consultorio"],
            e=m["ninguno"], re=r["ninguno"], pe=share["ninguno"], y=str(stats["padron_year"]))]
    if m["sin_dato"]:
        parts.append(tr("{n} municipios del mapa no están en el catálogo y quedan sin color.",
                        "{n} of the map's municipalities are not in the catalogue and stay uncoloured.").format(
            n=m["sin_dato"]))
    if moved:
        parts.append(tr("{m}, que el catálogo aún no tiene en su lista de municipios, toma los centros que el "
                        "catálogo pone en {o} con una localidad de su nombre.",
                        "{m}, which the catalogue's list of municipalities does not have yet, takes the centres the "
                        "catalogue codes to {o} with a locality of its name.").format(
            m=and_list(list(moved)), o=and_list(sorted({f for fs in moved.values() for f in fs}))))
    parts += [
        tr("Un hexágono toma la categoría de la mayoría de sus residentes: cada municipio cuenta con los residentes "
           "que el mapa pone en ese hexágono, y un empate va a la categoría que aparece antes en la leyenda.",
           "A hex takes the category of most of its residents: each municipality counts with the residents the map "
           "puts on that hex, and a tie goes to the category listed first in the legend."),
        tr("Un consultorio depende del centro de salud de su zona básica. Las {ads} zonas que el catálogo llama "
           "«Localidad adscrita a la ZONA BÁSICA: X» cuentan como la zona X, y un municipio con centros en varias zonas "
           "suma los centros de salud de todas. De los {b} municipios con solo consultorio, {one} tienen sus centros de "
           "salud en un solo municipio, {sev} en varios (la ficha los nombra y da la distancia al más cercano) y {no} "
           "están en zonas sin ningún centro de salud en el catálogo; su ficha lo dice. Hay {z1} zonas básicas con un "
           "centro de salud, {zn} con varios y {z0} sin ninguno.",
           "A local clinic depends on the health centre of its basic health zone. The {ads} zones the catalogue calls "
           "«Localidad adscrita a la ZONA BÁSICA: X» count as zone X, and a municipality with centres in several "
           "zones adds up the health centres of all of them. Of the {b} municipalities with only a local clinic, {one} "
           "have their health centres in a single municipality, {sev} in several (the tooltip names them and gives "
           "the distance to the nearest) and {no} are in zones with no health centre in the catalogue; their tooltip "
           "says so. {z1} basic health zones have one health centre, {zn} several and {z0} none.").format(
            ads=z["adscribed"], b=m["consultorio"], one=d["one"], sev=d["several"], no=d["zone_without_cs"],
            z1=z["one_cs"], zn=z["several_cs"], z0=z["no_cs"]),
    ]
    if km:
        parts.append(tr(
            "La distancia es la línea recta entre las capitales municipales del SIANE (Instituto Geográfico Nacional), "
            "una convención de este mapa que no sigue ninguna carretera: mediana, {md} km; nueve de cada diez, a {p90} "
            "km o menos; la mayor, {mx} km. Es la línea que se dibuja al pasar el ratón o tocar un hexágono.",
            "The distance is the straight line between the SIANE municipal capitals (Instituto Geográfico Nacional), a "
            "convention of this map that follows no road: median {md} km; nine in ten, {p90} km or less; the longest, "
            "{mx} km. It is the line drawn when you hover over or tap a hex.").format(
            md=Num(km["median"], KM_DIGITS), p90=Num(km["p90"], KM_DIGITS), mx=Num(km["max"], KM_DIGITS)))
    parts.append(tr(
        "La clase de cada centro la decide su comunidad autónoma según su papel en la zona, sea cual sea su tamaño, y "
        "hay consultorios grandes que abren todos los días. El catálogo no trae horarios: no dice cuántos días pasa "
        "consulta el médico en cada consultorio.",
        "Each centre's kind is the one its region gives it for its role in the zone, whatever its size, and some "
        "large local clinics open every day. The catalogue has no opening hours: it does not say how many days the "
        "doctor sees patients at each local clinic."))
    return Text(**{lang: " ".join(p[lang] for p in parts) for lang in ("es", "en")})


# ------------------------------------------------------------------ the lens


def lens(world: dict, weights: list, padron: dict, proj, municipalities: list[dict],
         data: dict | None = None) -> tuple[dict, dict]:
    """The lens and its two files ({PLACES: the tooltip lines, FILE: the walker's data}). `municipalities`: SIANE's
    (with each capital, `centre`); `data`: the interim of SOURCE (loaded when omitted)."""
    payload = load_interim_payload(SOURCE) if data is None else data
    data = payload["data"]
    geoids = world["counties"]
    siane = {mu["geoid"]: mu for mu in municipalities}
    centre = {g: tuple(mu["centre"]) for g, mu in siane.items()}
    year = padron["year"]
    names = {g: padron["municipalities"].get(g, {}).get("display") or siane[g]["name"] for g in geoids}
    pops = {g: padron["municipalities"].get(g, {}).get("pop", {}).get(str(year)) or 0 for g in geoids}
    centres, moved = reassign(data["centres"], data["municipalities"], {g: siane[g]["name"] for g in geoids})
    cat = categories(centres, data["municipalities"], geoids)
    deps = dependency(centres, data["zones"])
    counts: dict[str, Counter] = {}
    for c in centres:
        counts.setdefault(c["municipality"], Counter())[c["type"]] += 1
    recs = {g: record(g, cat[g], counts.get(g, Counter()), deps.get(g), data["zones"], names, centre) for g in geoids}
    stats = figures(cat, pops, centres, data["zones"], recs, names, year)
    hexes = hex_units(_units({g: None for g in geoids}), geoids, weights)
    keys = hexes["keys"]
    index = {k: i for i, k in enumerate(keys)}
    ap_year = data["year"]
    out = {
        "id": LENS, "group": "life", "name": NAME,
        "heading": tr("Centro de salud, consultorio o ninguno", "Health centre, local clinic or neither"),
        "icon": "l-primary-care", "emoji": "🩺",
        "unit": tr("centro de la mayoría de los residentes", "centre of most residents"),
        "format": "category", "scale": "linear", "domain": [0, len(CATEGORIES) - 1],
        "ramp": [color for _, _, color in CATEGORIES], "higher_is": "neutral",
        "source": SOURCE, "also_sources": ["ine_padron", "siane"],
        "categories": [{"id": key, "name": name, "color": color} for key, name, color in CATEGORIES],
        "null_label": NULL_LABEL.format(y=str(ap_year)), "touch_details": True,
        "note": note(stats), "description": description(stats, ap_year, data["updated"], {names[g]: [names[f] for f in fs] for g, fs in moved.items()}),
        "stats": stats, "values": hex_values([cat[g] for g in geoids], weights), "places_from": PLACES,
    }
    walker = {
        "xy": [[round(v, 1) for v in proj(*centre[k])] for k in keys],
        "kind": [cat[k] for k in keys],
        "to": [[index[t[0]] for t in recs[k]["to"]] if recs[k].get("to") else None for k in keys],
    }
    print(f"    {LENS}: " + ", ".join(f"{k} {v}" for k, v in stats["municipalities"].items())
          + f"; km to the nearest health centre {stats['km']}")
    return out, {PLACES: places_file([line(names[k], recs[k], ap_year) for k in keys], hexes["labels"]),
                 FILE: walker}


# ------------------------------------------------------------------ check


def problems(the_lens: dict, places: dict, walker: dict, expected: Counter | None = None) -> list[str]:
    """What is wrong with the built lens, its tooltip lines and the walker's data: arrays out of line, a municipality
    without a line, category counts that are not the stats' (or `expected`'s, the interim's), a link that does not end
    at a municipality with a centro de salud, a hex whose value is not the category of one of its municipalities (or
    not theirs when they all share one)."""
    out = []
    names, labels, kind, to = places["names"], places["labels"], walker["kind"], walker["to"]
    if not len(names) == len(walker["xy"]) == len(kind) == len(to):
        return [f"{len(names)} lines, {len(walker['xy'])} capitals, {len(kind)} kinds, {len(to)} links"]
    stats = the_lens["stats"]["municipalities"]
    if len(names) != sum(stats.values()):
        out.append(f"{len(names)} lines for {sum(stats.values())} municipalities")
    have = Counter(KEYS[k] if k is not None else "sin_dato" for k in kind)
    if any(have[k] != v for k, v in stats.items()):
        out.append(f"kinds {dict(have)} are not the stats' {stats}")
    if expected is not None and any(have[k] != expected.get(k, 0) for k in stats):
        out.append(f"kinds {dict(have)} are not the interim's {dict(expected)}")
    bad = [i for i, t in enumerate(to) if t is not None and (kind[i] != CONSULTORIO or not t or any(
        not 0 <= j < len(kind) or kind[j] != CS for j in t))]
    if bad:
        out.append(f"{len(bad)} links that do not run from a consultorio to centros de salud, first {bad[:5]}")
    values = the_lens["values"]
    if len(values) != len(labels):
        return out + [f"{len(values)} hexes, {len(labels)} in {PLACES}.json"]
    odd = []
    for i, (v, ks) in enumerate(zip(values, labels)):
        held = {kind[k] for k in ks or () if kind[k] is not None}
        if (v is None) != (not held) or v is not None and v not in held:
            odd.append(i)
    if odd:
        out.append(f"{len(odd)} hexes whose value is not the category of their municipalities, first {odd[:5]}")
    return out


def expected_counts() -> Counter | None:
    """The category counts recomputed from the interims, for the country's own map; None without them."""
    if not all((interim_dir() / f"{s}.json").exists() for s in (SOURCE, "siane", "_world")):
        return None
    data, siane = load_interim(SOURCE), load_interim("siane")["municipalities"]
    geoids = load_interim("_world")["counties"]
    names = {mu["geoid"]: mu["name"] for mu in siane}
    centres, _ = reassign(data["centres"], data["municipalities"], {g: names[g] for g in geoids})
    return Counter(KEYS[k] if k is not None else "sin_dato"
                   for k in categories(centres, data["municipalities"], geoids).values())


def check(web_dir) -> list[tuple[str, str]]:
    """The lens, its tooltip lines and the walker's data agree (problems); for the country's own map, its counts are
    the interim's. WARNs a straight line over WARN_KM km; NOTEs the most populous municipalities with no centre (a
    double-named centre in a neighbour can hide behind one) and a catalogue edition that may be stale. Nothing to check
    on another country's map."""
    if active().id != "es":
        return []
    web = Path(web_dir)
    lenses = lens_files.load(web, optional=True)
    if lenses is None:
        return [("NOTE", f"{LENS}: no lenses.json yet")]
    the_lens = next((l for l in lenses["lenses"] if l["id"] == LENS), None)
    paths = [web / f"{PLACES}.json", web / f"{FILE}.json"]
    if the_lens is None or not all(p.exists() for p in paths):
        return [("FAIL", f"{LENS}: the lens, {PLACES}.json or {FILE}.json is missing")]
    places, walker = (json.loads(p.read_text()) for p in paths)
    own = web.resolve() == store_web_dir().resolve()
    found = problems(the_lens, places, walker, expected_counts() if own else None)
    out = [("FAIL", f"{LENS}: {p}") for p in found]
    s = the_lens["stats"]
    if s["km"] and s["km"]["max"] > WARN_KM:
        out.append(("WARN", f"{LENS}: a straight line of {s['km']['max']} km to the nearest health centre (over "
                            f"{WARN_KM}); check it"))
    out.append(("NOTE", f"{LENS}: most populous municipalities with no centre in the catalogue (review them): "
                        + ", ".join(f"{n} ({p})" for n, p in s["largest_none"])))
    if sanidad.stale(sanidad.AP_YEAR):
        out.append(("NOTE", f"{LENS}: catalogue edition {sanidad.AP_YEAR}; a newer one may be out"))
    if not found:
        out.append(("PASS", f"{LENS}: " + ", ".join(f"{k} {v}" for k, v in s["municipalities"].items())
                            + f"; {sum(1 for t in walker['to'] if t)} municipalities linked to their health centres"))
    return out

"""Where the public hospitals and the urgent care points are, and which of them each municipality is routed to
(DECISIONS E235, E236, E168). Pure functions, no Source: the CartoCiudad fetch (cartociudad.py) uses them to know what
to ask the geocoder and the router, and the builder (build/spain_health.py) runs them again on the cached answers, so
both always agree on the destinations, the origins and the pairs.

* **Public network** (E235): general hospitals (CNH class C11) of a public body (dependency codes 1–8), or private,
  NGO or mutual-insurer hospitals whose concierto makes them part of the public network (RUP, substitute concierto),
  plus the cited PUBLIC_EXCEPTIONS (a regional public hospital the CNH files as private), less the prison hospitals.
* **Urgent care points** (E236): every CatDUE point but the Saturday-morning ones (GS).
* **Placing** (E168): a hospital goes to (1) an OpenStreetMap hospital in the same SIANE municipality whose name shares
  at least JACCARD of its distinctive words, the town's own name left out on both sides (a name that is only its
  town's matches the OSM name that says the same of the hospital, word for word); else (1b) one in another
  municipality of the same province whose municipality the CNH name itself names ("Hospital Palma del Rio", coded in
  Córdoba; the hospital then counts in that municipality and keeps the CNH's as `cnh_municipality`); else (2) the
  CartoCiudad geocoder's best answer for "address, municipality", when it is in that municipality and of a kind in
  GEO_TYPES; else (3) its first candidate in that municipality (looked up by id when the candidate has no point); else
  (4) the municipality's capital. An OSM match is refused when the OSM name carries a private brand the CNH's does
  not (BRANDS), when two equally good OSM hospitals lie more than TIE_M apart, or when another CNH hospital matches
  the same OSM one at least as well. Urgent care points
  start at (2); before (4), a point whose CatDUE locality is not the capital goes to that population entity (3b,
  `locality`), and is left out when the geocoder does not find it. Every answer is checked against the INE code and
  against the municipality's outline (within OUTSIDE_KM): the geocoder ignores its own filters.
* **Routes** that come back shorter than their straight line stopped at a road short of the destination: they count
  as not found (`route_value`), like the pairs with no road at all.
* **Origins and candidates**: a municipality is routed from its SIANE capital to the K destination sites nearest in a
  straight line; if none of them is reachable by road (another island), to the next K, up to MAX_CANDIDATES. When no
  route at all leaves the capital (the router snapped it to a stretch of road it cannot leave), it is routed once more
  from the geocoder's population entity of the same name (`origin: toponym`).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterable
from typing import NamedTuple

from ...core.geo import Shape, ShapeIndex, flat_km, lonlat_scale

GEO_TYPES = ("portal", "callejero", "toponimo")  # geocoder answers precise enough to place a building
PLACE_TYPES = ("poblacion",)  # a population entity: where a locality or a municipality's town is
JACCARD = 0.5  # share of distinctive name words an OSM hospital must share with the CNH's
TIE_M = 300  # two equally good OSM hospitals further apart than this are two places: the name does not decide
K_HOSPITAL = 4  # nearest hospitals routed per municipality
K_URGENT = 3  # nearest urgent care points routed per municipality
MAX_CANDIDATES = 9  # batches of K up to this many before a municipality is left without a route
PUBLIC_DEPENDENCIES = range(1, 9)  # INGESA, regional health services, other public bodies, Diputación, municipality…
PUBLIC_AGREEMENTS = {"Red de utilización pública (RUP)", "Concierto sustitutorio"}
# General hospitals of a regional public network that the CNH files as private without concierto (CNH code → the act
# that puts it in the network). Each one is checked against the region's own catalogue (E235).
PUBLIC_EXCEPTIONS = {
    "250156": "Espitau Val d'Aran (Aran Salut): in the SISCAT by Orden SLT/27/2015, de 5 de febrero, DOGC 17-02-2015",
}
# CNH hospitals whose name shares nothing with their OSM one and whose address the geocoder does not find, linked by
# hand (E168): CNH code → (OSM id, the evidence).
ALIASES = {
    "080958": ("way/149307559", "Hospital de Sabadell, Calle Parc Taulí 1: OSM Hospital Universitari Parc Taulí"),
    "360340": ("way/38661318", "Complexo Hospitalario Universitario de Pontevedra, Calle Mourente: OSM Hospital "
                               "Montecelo, in Mourente"),
    "070388": ("way/115020737", "Hospital Mateu Orfila, Ronda Malbúger 1: OSM Hospital de Maó, 200 m from the "
                                "«Hospital Mateu Orfila» bus stop in Malbúger"),
}
PRISON = re.compile(r"penitenci", re.IGNORECASE)  # prison hospitals: not open to the public
GENERAL = "C11"  # CNH class: general hospitals
SATURDAY = "GS"  # CatDUE «guardias de sábado»: Saturday mornings only
METHODS = ("osm", "osm_named", "address", "street", "locality", "capital")
OUTSIDE_KM = 1.0  # a geocoder answer further than this outside its municipality's outline is not taken
DETOUR_MIN = 0.98  # a route is at least this share of the straight line…
SNAP_M = 500  # …less this, the router's walk from each point to its nearest road; a shorter one stopped short
# Words that say what a place is, not which one: left out of the name match.
GENERIC = {
    "hospital", "hospitalario", "hospitalaria", "hospitales", "clinica", "clinic", "clinico", "universitario",
    "universitaria", "universitari", "general", "comarcal", "provincial", "complejo", "complexo", "consorci",
    "consorcio", "centro", "centre", "sanitario", "sanitaria", "de", "del", "la", "las", "los", "el", "lo", "y", "i",
    "e", "d", "l", "s", "a", "en", "hu", "h", "chu", "sl", "sa", "slu", "fundacion", "fundacio",
}
# Private hospital groups and mutual insurers: an OSM hospital whose name carries one is not a CNH hospital whose name
# does not (Hospital Quirónsalud Lugo is not the Complexo Hospitalario Universitario de Lugo).
BRANDS = {
    "quiron", "quironsalud", "fremap", "vithas", "hm", "sanitas", "asisa", "nisa", "viamed", "hla", "recoletas",
    "hospiten", "imed", "imq", "juaneda", "ribera", "asepeyo", "ibermutua", "mutua", "umivale", "fraternidad",
    "mapfre", "dkv", "adeslas", "ruber", "teknon", "dexeus", "povisa", "cosaga", "egarsat", "solimat",
}
MIN_KM = 1e-9


def public_network(h: dict) -> bool:
    """A hospital of the public network (by dependency and concierto; the class is checked apart)."""
    return h.get("dependency") in PUBLIC_DEPENDENCIES or h.get("agreement") in PUBLIC_AGREEMENTS


def public_hospitals(hospitals: list[dict]) -> list[dict]:
    return [h for h in hospitals if h["class"] == GENERAL and (public_network(h) or h["code"] in PUBLIC_EXCEPTIONS)
            and not PRISON.search(h["name"])]


def left_out(hospitals: list[dict]) -> list[dict]:
    """The general hospitals outside the public network (the check lists those that would change a municipality)."""
    kept = {h["code"] for h in public_hospitals(hospitals)}
    return [h for h in hospitals if h["class"] == GENERAL and h["code"] not in kept]


def urgent_points(points: list[dict]) -> list[dict]:
    return [p for p in points if p["kind"] != SATURDAY]


INVISIBLE = re.compile("[\u00ad\u200b\u200c\u200d\u2060\ufeff]")  # soft hyphen, zero-width spaces


def normalise_address(s: str) -> str:
    """An address as the geocoder finds it best: no invisible characters (a soft hyphen in "Parc Taulí 1"), no
    trailing " -" (CNH), no "Nº" before the number, no "S/N", no quotes (the geocoder answers HTTP 500 to them), and a
    number written twice in a row once ("Vía Ibérica 1-15 1-15")."""
    s = INVISIBLE.sub("", s or "")
    s = re.sub(r"\s+-\s*$", "", re.sub(r'["«»“”]', "", s))
    s = re.sub(r"\bN[º°o]\s*\.?\s*(?=\d)", "", s)
    s = re.sub(r",?\s*\bS/N\b\.?", "", s, flags=re.IGNORECASE)
    s = re.sub(r"(?<!\S)(\S*\d\S*)(?:\s+\1)+(?!\S)", r"\1", s)
    return " ".join(s.split()).strip(" ,")


def query(address: str, municipality: str) -> str:
    """The geocoder query of a destination: "normalised address, municipality name"."""
    a = normalise_address(address)
    return f"{a}, {municipality}" if a else municipality


def name_tokens(s: str) -> set[str]:
    """The distinctive words of a name: lower case, no accents, GENERIC words left out."""
    plain = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return {w for w in re.split(r"[^a-z0-9]+", plain) if w and w not in GENERIC}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a or b else 0.0


def same_place(name: str, municipality: str) -> bool:
    """A locality that is its municipality's town: empty, or one of its names with or without more words ("LA OLIVA"
    and "La Oliva", "VILLA DE MOYA" and "Moya", "MELIDE (SAN PEDRO)" and "Melide": the parish in brackets is left
    out), in any of either's languages ("BOAL/BUAL", "Castelló de la Plana/Castellón de la Plana")."""
    mine = [name_tokens(part) for part in re.sub(r"\([^)]*\)", " ", name or "").split("/")]
    if not any(mine):
        return True
    theirs = [t for part in municipality.split("/") if (t := name_tokens(part))]
    return any(a and (a <= b or b <= a) for a in mine for b in theirs)


class Municipalities:
    """SIANE municipalities: capital, outline and which one holds a point (lon/lat)."""

    def __init__(self, municipalities: list[dict]):
        self.codes = [m["geoid"] for m in municipalities]
        self.centre = {m["geoid"]: tuple(m["centre"]) for m in municipalities}
        self.name = {m["geoid"]: m["name"] for m in municipalities}
        self.shapes = [Shape([[tuple(p) for p in r] for r in m["rings"]]) for m in municipalities]
        self.shape = dict(zip(self.codes, self.shapes))
        self.index = ShapeIndex(self.shapes, cell_km=0.5)  # degrees, here

    def locate(self, lonlat) -> str | None:
        k = self.index.locate(*lonlat)
        return self.codes[k] if k >= 0 else None

    def outside_km(self, code: str, lonlat) -> float:
        """How far a point lies outside a municipality's outline, in km (0 inside)."""
        kx, ky = lonlat_scale(lonlat[1])
        return self.shape[code].distance(lonlat[0], lonlat[1], kx, ky)


def key(ep: str, q: str) -> str:
    """A geocoder request: endpoint ("find", "candidates" or "find_id") and its query ("id|type" for find_id)."""
    return f"{ep}|{q}"


def _point(answer: dict | None, code: str, munis: Municipalities, kinds=GEO_TYPES) -> tuple[float, float] | None:
    """An answer's point when it is of one of `kinds`, says it is in `code` and lies within OUTSIDE_KM of its outline
    (the geocoder can label a street of another town with the code it was asked for)."""
    if answer and answer.get("muniCode") == code and answer.get("type") in kinds and answer.get("lat"):
        p = (round(answer["lng"], 5), round(answer["lat"], 5))
        return p if munis.outside_km(code, p) <= OUTSIDE_KM else None
    return None


def _by_id(cand: dict, code: str, geocoded: dict, munis: Municipalities, kinds) -> tuple[tuple | None, str | None]:
    """A candidate's point, from the candidate itself or, when it comes without one, from find?id: (point, None),
    (None, request key) while that answer is to be fetched, (None, None) when there is none."""
    if p := _point(cand, code, munis, kinds):
        return p, None
    k = key("find_id", f"{cand['id']}|{cand['type']}")
    if k not in geocoded:
        return None, k
    return _point(geocoded[k], code, munis, kinds), None


def geocode(q: str, code: str, geocoded: dict, munis: Municipalities) -> tuple[tuple | None, str | None, str | None]:
    """Steps (2) and (3) for one query in municipality `code`: (lon/lat, method, None) when placed, (None, None,
    request key) when an answer is still to be fetched, (None, None, None) when the geocoder has nothing usable."""
    k = key("find", q)
    if k not in geocoded:
        return None, None, k
    if p := _point(geocoded[k], code, munis):
        return p, "address", None
    k = key("candidates", q)
    if k not in geocoded:
        return None, None, k
    cand = next((c for c in geocoded[k] or [] if c.get("muniCode") == code and c.get("type") in GEO_TYPES), None)
    if cand is None:
        return None, None, None
    p, wait = _by_id(cand, code, geocoded, munis, GEO_TYPES)
    return p, ("street" if p else None), wait


LEADING_ARTICLE = re.compile(r"\((el|la|los|las|les|lo|a|o|os|as|es|sa|l')\)", re.IGNORECASE)


def place_names(name: str) -> list[str]:
    """A catalogue locality as the geocoder knows it, one name per language ("/"): its article in front ("TOVA (LA)"
    → "LA TOVA") and its parish in brackets left out ("PROBA DE NAVIA (A) (SANTA MARÍA MADANELA)" → "A PROBA DE
    NAVIA"; "RUSECU/RIOSECO" → "RUSECU", "RIOSECO")."""
    out = []
    for part in name.split("/"):
        article = LEADING_ARTICLE.search(part)
        bare = " ".join(re.sub(r"\([^)]*\)", " ", part).split())
        if bare:
            out.append(f"{article.group(1)} {bare}" if article else bare)
    return out


def population_entity(name: str, code: str, geocoded: dict, munis: Municipalities) -> tuple[tuple | None, str | None]:
    """Where the geocoder puts the population entity `name` of municipality `code` (its first `poblacion` candidate
    there with the same words, in the first of the name's languages that has one): (point, None), (None, request key)
    while an answer is to be fetched, (None, None)."""
    for one in place_names(name):
        k = key("candidates", f"{one}, {munis.name[code]}")
        if k not in geocoded:
            return None, k
        want = name_tokens(one)
        cand = next((c for c in geocoded[k] or [] if c.get("muniCode") == code and c.get("type") in PLACE_TYPES
                     and name_tokens(c.get("poblacion") or "") == want), None)
        if cand:
            p, wait = _by_id(cand, code, geocoded, munis, PLACE_TYPES)
            if p or wait:
                return p, wait
    return None, None


class Placing(NamedTuple):
    placed: list[dict]  # [{**dest, lonlat, placed}]
    pending: set[str]  # geocoder requests still to fetch
    dropped: list[dict]  # urgent care points in a locality the geocoder does not find (never put at the capital)


def _place(dests: Iterable[tuple[dict, str, str, tuple | None, str]], geocoded: dict, munis: Municipalities) -> Placing:
    """[(dest, code, query, (osm lon/lat, method, municipality) or None, locality)] placed by steps 1–4."""
    out, pending, dropped = [], set(), []
    for d, code, q, osm, locality in dests:
        if code not in munis.centre:
            continue  # a municipality SIANE does not have (merged or new): nothing to place it in
        if osm:
            (p, how, where), wait = osm, None
            if where != code:
                d = {**d, "municipality": where, "cnh_municipality": code}
        else:
            p, how, wait = geocode(q, code, geocoded, munis)
        if p is None and not wait and not same_place(locality, munis.name[code]):
            p, wait = population_entity(locality, code, geocoded, munis)
            how = "locality"
            if p is None and not wait:
                dropped.append(d)
                continue
        if wait:
            pending.add(wait)
        if p is None:
            p, how = munis.centre[code], "capital"
        out.append({**d, "lonlat": list(p), "placed": how})
    return Placing(out, pending, dropped)


def _branded(names: Iterable[str], mine_all: set[str]) -> bool:
    return any((name_tokens(n) & BRANDS) - mine_all for n in names)


ARTICLES = {"de", "del", "la", "las", "los", "el", "lo", "y", "i", "e", "d", "l", "s", "a", "en"}


def words(s: str) -> set[str]:
    """Every word of a name, GENERIC ones included: lower case, no accents."""
    plain = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return {w for w in re.split(r"[^a-z0-9]+", plain) if w}


def kind_words(name: str, town: set[str]) -> set[str]:
    """What a name says about the hospital once its town, its articles and the word "hospital" are out: "general",
    "universitario", "clinic", "provincial"… A name that is only its town's is matched on these, all of them."""
    return words(name) - town - ARTICLES - {"hospital"}


def _unique(found: list[dict]) -> dict | None:
    """The first of `found` when they all lie within TIE_M of each other (one place), else None."""
    if not found or any(flat_km(a["lonlat"], b["lonlat"]) * 1000 > TIE_M for a in found for b in found):
        return None
    return found[0]


def _best_osm(name: str, town: set[str], osm: Iterable[dict]) -> tuple[dict | None, float]:
    """The OSM hospital that is the CNH hospital `name` in a town whose words are `town`, and its score.

    With distinctive words left once the town's are out of both names, the OSM hospital whose names share the most
    (≥ JACCARD). With none left ("Hospital General de Valdepeñas"), the OSM hospital whose name says the same about
    the hospital, word for word ("general"; "Hospital de Barcelona" is not "Hospital Clínic de Barcelona"). Never one
    whose name carries a private brand the CNH's does not, and never when equally good ones lie more than TIE_M
    apart."""
    mine_all = name_tokens(name)
    mine = mine_all - town
    osm = [o for o in osm if not _branded(o["names"], mine_all)]
    if not mine:
        kind = kind_words(name, town)
        return (best, 1.0) if (best := _unique([o for o in osm if any(kind_words(n, town) == kind
                                                                       for n in o["names"])])) else (None, 0.0)
    scored = [(max(jaccard(mine, name_tokens(n) - town) for n in o["names"]), o) for o in osm]
    scored = [(s, o) for s, o in scored if s >= JACCARD]
    if not scored:
        return None, 0.0
    top = max(s for s, _ in scored)
    best = _unique([o for s, o in scored if s == top])
    return (best, top) if best else (None, 0.0)


def town_words(*names: str) -> set[str]:
    return set().union(*(name_tokens(n) for n in names))


def osm_match(h: dict, osm_in: dict[str, list[dict]], munis: Municipalities) -> tuple | None:
    """(lon/lat, method, municipality, OSM id, score) of h's OSM hospital: one of its own municipality (step 1), else
    one of another municipality of its province that h's name names (step 1b: the CNH code is wrong or older than
    SIANE). None if neither matches."""
    code, mine_all = h["municipality"], name_tokens(h["name"])
    town = town_words(munis.name[code], h.get("municipality_name") or "")
    best, score = _best_osm(h["name"], town, osm_in.get(code, []))
    if best:
        return tuple(best["lonlat"]), "osm", code, best["id"], score
    for c in sorted(c for c in osm_in if c[:2] == code[:2] and c != code and name_tokens(munis.name[c])
                    and name_tokens(munis.name[c]) <= mine_all):
        best, score = _best_osm(h["name"], town | name_tokens(munis.name[c]), osm_in[c])
        if best:
            return tuple(best["lonlat"]), "osm_named", c, best["id"], score
    return None


def osm_matches(hospitals: list[dict], osm: list[dict], munis: Municipalities) -> dict[str, tuple]:
    """{CNH code: osm_match} for the hospitals given, or their ALIASES; an OSM hospital goes only to the CNH hospital
    that matches it best: when two match it equally, neither takes it."""
    osm_in = osm_by_municipality(osm, munis)
    by_id = {o["id"]: o for o in osm}
    found = {h["code"]: m for h in hospitals
             if h["municipality"] in munis.centre and (m := osm_match(h, osm_in, munis))}
    for h in hospitals:  # a hand link wins over any name match
        if (a := ALIASES.get(h["code"])) and (o := by_id.get(a[0])) and munis.locate(o["lonlat"]) == h["municipality"]:
            found[h["code"]] = (tuple(o["lonlat"]), "osm", h["municipality"], o["id"], math.inf)
    by_osm: dict[str, list[tuple[float, str]]] = {}
    for code, m in found.items():
        by_osm.setdefault(m[3], []).append((m[4], code))
    out = {}
    for claims in by_osm.values():
        claims.sort(reverse=True)
        if len(claims) == 1 or claims[0][0] > claims[1][0]:
            out[claims[0][1]] = found[claims[0][1]]
    return out


def osm_by_municipality(osm: list[dict], munis: Municipalities) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for o in osm:
        if code := munis.locate(o["lonlat"]):
            out.setdefault(code, []).append(o)
    return out


def place_hospitals(hospitals: list[dict], osm: list[dict], geocoded: dict, munis: Municipalities) -> Placing:
    """The public general hospitals, placed (steps 1–4)."""
    public = public_hospitals(hospitals)
    matched = osm_matches(public, osm, munis)
    return _place(((h, h["municipality"], query(h["address"], munis.name.get(h["municipality"], "")),
                    m[:3] if (m := matched.get(h["code"])) else None, "") for h in public), geocoded, munis)


def place_points(points: list[dict], geocoded: dict, munis: Municipalities) -> Placing:
    """The urgent care points, placed (steps 2–4, with the locality before the capital)."""
    return _place(((p, p["municipality"], query(p["address"], munis.name.get(p["municipality"], "")), None,
                    p.get("locality") or "") for p in urgent_points(points)), geocoded, munis)


def geocode_queries(hospitals: list[dict], osm: list[dict], points: list[dict], geocoded: dict,
                    munis: Municipalities) -> set[str]:
    """The geocoder requests still needed to place every destination (run again after fetching them: a failed
    `find` asks for `candidates` next, and a candidate without a point for `find_id`)."""
    return place_hospitals(hospitals, osm, geocoded, munis).pending | place_points(points, geocoded, munis).pending


def sites(placed: list[dict]) -> tuple[list[tuple], list[list[int]]]:
    """Distinct positions of the placed destinations, and the destinations at each, so two services in one building
    take one candidate slot and one route."""
    at: dict[tuple, list[int]] = {}
    for i, d in enumerate(placed):
        at.setdefault(tuple(d["lonlat"]), []).append(i)
    return list(at), list(at.values())


def candidates(origin, places: list[tuple], n: int = MAX_CANDIDATES) -> list[int]:
    """Indices of the n places nearest `origin` in a straight line (lon/lat), nearest first."""
    kx, ky = lonlat_scale(origin[1])
    d = [((p[0] - origin[0]) * kx) ** 2 + ((p[1] - origin[1]) * ky) ** 2 for p in places]
    return sorted(range(len(places)), key=lambda i: (d[i], i))[:n]


def pair(origin, dest) -> tuple:
    """A route's key: origin and destination lon/lat at 5 decimals (about a metre)."""
    return (round(origin[0], 5), round(origin[1], 5), round(dest[0], 5), round(dest[1], 5))


def best_route(origin, ranked: list[int], places: list[tuple], routes: dict, k: int):
    """The fastest routed place among the first batch of k ranked places that has any road route, trying the next
    batch only when a whole batch is unreachable. Returns ((seconds, metres, place index, rank) or None, missing pairs):
    with missing pairs the answer is not known yet. A place at the origin itself (a destination placed at its
    municipality's capital) is 0 s away and needs no route."""
    def known(p):
        return (0, 0) if p[:2] == p[2:] else routes[p]

    for start in range(0, len(ranked), k):
        batch = ranked[start:start + k]
        keys = [pair(origin, places[i]) for i in batch]
        missing = [p for p in keys if p not in routes and p[:2] != p[2:]]
        if missing:
            return None, missing
        found = [(t[1], t[0], i, start + r) for r, (i, p) in enumerate(zip(batch, keys)) if (t := known(p)) is not None]
        if found:
            return min(found), []
    return None, []


class Best(NamedTuple):
    route: tuple | None  # (seconds, metres, place index, rank), or None: no road route
    missing: list[tuple]  # route pairs still to fetch
    geocode: str | None  # a geocoder request still to fetch (the toponym origin)
    origin: str  # "capital", or "toponym" when the route leaves from the town the geocoder finds
    start: tuple  # where the route leaves from (lon/lat)


def route_from(code: str, munis: Municipalities, places: list[tuple], routes: dict, k: int, geocoded: dict) -> Best:
    """best_route from municipality `code`'s capital; when no route at all leaves it, from the population entity of
    the municipality's name (once: kept as no route when that fails too)."""
    o = munis.centre[code]
    best, missing = best_route(o, candidates(o, places), places, routes, k)
    if best or missing:
        return Best(best, missing, None, "capital", o)
    t, wait = population_entity(munis.name[code], code, geocoded, munis)
    if wait or t is None or tuple(t) == tuple(o):
        return Best(None, [], wait, "capital", o)
    best, missing = best_route(t, candidates(t, places), places, routes, k)
    return Best(best, missing, None, "toponym", t) if best or missing else Best(None, [], None, "capital", o)


def straight_km(route_key: tuple) -> float:
    return flat_km(route_key[:2], route_key[2:])


def stops_short(route_key: tuple, metres: float) -> bool:
    """A route shorter than its straight line (less the snapping slack) ended at a road short of its destination (a
    point the router's network does not reach, Playa Blanca in Yaiza)."""
    return metres < straight_km(route_key) * 1000 * DETOUR_MIN - SNAP_M


def route_value(route_key: tuple, metres: float | None, seconds: float | None) -> tuple | None:
    """A cached route as best_route reads it: (metres, seconds), or None when the router found no road or the route
    stopped short."""
    return None if metres is None or stops_short(route_key, metres) else (metres, seconds)


def implied_kmh(metres: float, seconds: float) -> float:
    return metres / 1000 / (seconds / 3600) if seconds > 0 else math.inf

"""Where the public hospitals and the urgent care points are, and which of them each municipality is routed to
(DECISIONS E166–E168). Pure functions, no Source: the CartoCiudad fetch (cartociudad.py) uses them to know what to
ask the geocoder and the router, and the builder (build/spain_health.py) runs them again on the cached answers, so both
always agree on the destinations and the pairs.

* **Public network** (E166): general hospitals (CNH class C11) of a public body (dependency codes 1–8), or private,
  NGO or mutual-insurer hospitals whose concierto makes them part of the public network (RUP, substitute concierto).
* **Urgent care points** (E167): every CatDUE point but the Saturday-morning ones (GS).
* **Placing** (E168): a hospital goes to (1) an OpenStreetMap hospital in the same SIANE municipality whose name shares
  at least JACCARD of its distinctive words, else (1b) one in another municipality of the same province whose name
  shares as much and whose municipality the CNH name itself names ("Hospital Palma del Rio", coded in Córdoba; the
  hospital then counts in that municipality and keeps the CNH's as `cnh_municipality`), else (2) the CartoCiudad
  geocoder's best answer for "address, municipality", when it is in that municipality and of a kind in GEO_TYPES,
  else (3) its first candidate in that municipality (looked up by id when the candidate has no point), else (4) the
  municipality's capital. Urgent care points start at (2). The geocoder ignores its own filters, so every answer is
  checked against the INE code and against the municipality's outline (within OUTSIDE_KM).
* **Routes** that come back shorter than their straight line stopped at a road short of the destination: they count
  as not found (`route_value`), like the pairs with no road at all.
* **Candidates**: a municipality is routed from its SIANE capital to the K destination sites nearest in a straight
  line; if none of them is reachable by road (another island), to the next K, up to MAX_CANDIDATES.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterable

from ...core.geo import Shape, ShapeIndex, flat_km, lonlat_scale

GEO_TYPES = ("portal", "callejero", "toponimo")  # geocoder answers precise enough to place a building
JACCARD = 0.5  # share of distinctive name words an OSM hospital must share with the CNH's
K_HOSPITAL = 4  # nearest hospitals routed per municipality
K_URGENT = 3  # nearest urgent care points routed per municipality
MAX_CANDIDATES = 9  # batches of K up to this many before a municipality is left without a route
PUBLIC_DEPENDENCIES = range(1, 9)  # INGESA, regional health services, other public bodies, Diputación, municipality…
PUBLIC_AGREEMENTS = {"Red de utilización pública (RUP)", "Concierto sustitutorio"}
GENERAL = "C11"  # CNH class: general hospitals
SATURDAY = "GS"  # CatDUE «guardias de sábado»: Saturday mornings only
METHODS = ("osm", "osm_named", "address", "street", "capital")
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
MIN_KM = 1e-9


def public_network(h: dict) -> bool:
    """A hospital of the public network (by dependency and concierto; the class is checked apart)."""
    return h.get("dependency") in PUBLIC_DEPENDENCIES or h.get("agreement") in PUBLIC_AGREEMENTS


def public_hospitals(hospitals: list[dict]) -> list[dict]:
    return [h for h in hospitals if h["class"] == GENERAL and public_network(h)]


def urgent_points(points: list[dict]) -> list[dict]:
    return [p for p in points if p["kind"] != SATURDAY]


def normalise_address(s: str) -> str:
    """An address as the geocoder finds it best: no trailing " -" (CNH), no "Nº" before the number, no "S/N", no
    quotes (the geocoder answers HTTP 500 to them)."""
    s = re.sub(r"\s+-\s*$", "", re.sub(r'["«»“”]', "", s or ""))
    s = re.sub(r"\bN[º°o]\s*\.?\s*(?=\d)", "", s)
    s = re.sub(r",?\s*\bS/N\b\.?", "", s, flags=re.IGNORECASE)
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


def _point(answer: dict | None, code: str, munis: Municipalities) -> tuple[float, float] | None:
    """An answer's point when it is precise, says it is in `code` and lies within OUTSIDE_KM of its outline (the
    geocoder can label a street of another town with the code it was asked for)."""
    if answer and answer.get("muniCode") == code and answer.get("type") in GEO_TYPES and answer.get("lat"):
        p = (round(answer["lng"], 5), round(answer["lat"], 5))
        return p if munis.outside_km(code, p) <= OUTSIDE_KM else None
    return None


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
    if p := _point(cand, code, munis):
        return p, "street", None
    k = key("find_id", f"{cand['id']}|{cand['type']}")
    if k not in geocoded:
        return None, None, k
    p = _point(geocoded[k], code, munis)
    return (p, "street", None) if p else (None, None, None)


def _place(dests: Iterable[tuple[dict, str, str, tuple | None]], geocoded: dict, munis: Municipalities):
    """[(dest, code, query, (osm lon/lat, method, municipality) or None)] → (placed [{**dest, lonlat, placed}],
    pending request keys)."""
    out, pending = [], set()
    for d, code, q, osm in dests:
        if code not in munis.centre:
            continue  # a municipality SIANE does not have (merged or new): nothing to place it in
        if osm:
            (p, how, where), wait = osm, None
            if where != code:
                d = {**d, "municipality": where, "cnh_municipality": code}
        else:
            p, how, wait = geocode(q, code, geocoded, munis)
        if wait:
            pending.add(wait)
        if p is None:
            p, how = munis.centre[code], "capital"
        out.append({**d, "lonlat": list(p), "placed": how})
    return out, pending


def _best_osm(mine: set[str], osm: Iterable[dict]) -> dict | None:
    """The OSM hospital whose names best share the distinctive words `mine` (≥ JACCARD; a tie keeps the first)."""
    best, score = None, JACCARD
    for o in osm:
        s = max(jaccard(mine, name_tokens(n)) for n in o["names"])
        if s >= score and (best is None or s > score):
            best, score = o, s
    return best


def osm_match(h: dict, osm_in: dict[str, list[dict]], munis: Municipalities) -> tuple | None:
    """(lon/lat, method, municipality) of h's OSM hospital: one of its own municipality (step 1), else one of another
    municipality of its province that h's name names (step 1b: the CNH code is wrong or older than SIANE). None if
    neither matches."""
    mine, code = name_tokens(h["name"]), h["municipality"]
    if best := _best_osm(mine, osm_in.get(code, [])):
        return tuple(best["lonlat"]), "osm", code
    named = [c for c in osm_in if c[:2] == code[:2] and c != code and name_tokens(munis.name[c]) <= mine
             and name_tokens(munis.name[c])]
    if best := _best_osm(mine, (dict(o, at=c) for c in sorted(named) for o in osm_in[c])):
        return tuple(best["lonlat"]), "osm_named", best["at"]
    return None


def osm_by_municipality(osm: list[dict], munis: Municipalities) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for o in osm:
        if code := munis.locate(o["lonlat"]):
            out.setdefault(code, []).append(o)
    return out


def place_hospitals(hospitals: list[dict], osm: list[dict], geocoded: dict, munis: Municipalities):
    """The public general hospitals, placed (steps 1–4). Returns (placed, pending geocoder requests)."""
    osm_in = osm_by_municipality(osm, munis)
    return _place(((h, h["municipality"], query(h["address"], munis.name.get(h["municipality"], "")),
                    osm_match(h, osm_in, munis)) for h in public_hospitals(hospitals)), geocoded, munis)


def place_points(points: list[dict], geocoded: dict, munis: Municipalities):
    """The urgent care points, placed (steps 2–4). Returns (placed, pending geocoder requests)."""
    return _place(((p, p["municipality"], query(p["address"], munis.name.get(p["municipality"], "")), None)
                   for p in urgent_points(points)), geocoded, munis)


def geocode_queries(hospitals: list[dict], osm: list[dict], points: list[dict], geocoded: dict,
                    munis: Municipalities) -> set[str]:
    """The geocoder requests still needed to place every destination (run again after fetching them: a failed
    `find` asks for `candidates` next, and a candidate without a point for `find_id`)."""
    return place_hospitals(hospitals, osm, geocoded, munis)[1] | place_points(points, geocoded, munis)[1]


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

"""The kilometre posts of Spain's roads, with each road's name: where «km 31 of the CL-626» is on the map (DECISIONS
F297, A392).

* **Posts**: the IGN's Red de Transporte (INSPIRE `tn:MarkerPost`) through its OGC API Features, `markerpost`
  collection, paged by `offset` following each page's `next` link until it has none. Only road posts are kept (`id`
  VIAL_PK…; the rest are railway posts), trimmed to one JSON line each, `[localid_vial, numero, lon, lat]` (a whole km,
  lon/lat to 5 decimals), in posts.jsonl. Its first line holds what the API matched (`numberMatched`), its timestamp
  and how many posts the API never returned (`missing`, all on pages that held only railway posts); a short page is asked again in smaller pages, and the fetch fails if a road
  post could be missing (assemble).
* **Names**: the posts carry the road's id, not its name. CartoCiudad's reverse geocoder (`type=portal`) at a post of
  the road answers `{type: "portal", address: <road>, portalNumber: <km>}`; a name is taken only when `portalNumber`
  is the post's own `numero` (the geocoder answered for that post, not for a road nearby) and that km is not 0, since
  the geocoder also answers portalNumber 0 for a plain street («LES CANALS» at the LL-11's km 6). The middle post of
  the road is asked first, then the first, the last and the second. One line per road in names.jsonl, `{"v": road, "name": name | null,
  "tried": [[numero, address, portalNumber], …]}`; a road whose requests failed has no line and is asked again on the
  next fetch, so an interrupted fetch resumes. The requests run like cartociudad.py's (JsonlRequests: WORKERS threads,
  RETRIES with BACKOFF).

Rejected (F297): the WFS `tn-ro:Road` carries the name but answers 502/503 for long roads, and the CNIG bulk download
refuses scripts.

Licence: «CC BY 4.0 scne.es» (the AccessConstraints of the IGN's transport WFS); CartoCiudad's credit for the names.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
from collections import defaultdict

from ...core.source import Source, SourceInfo
from .cartociudad import CREDIT as CARTOCIUDAD_CREDIT
from .cartociudad import FETCH_ERRORS, GEOCODER, JsonlRequests, read_jsonl, trim_geocode

ITEMS = "https://api-features.idee.es/collections/markerpost/items"
LIMIT = 10000
SUB_LIMIT = 1000  # a short page is asked again in pages of this size
POSTS_FILE = "posts.jsonl"
NAMES_FILE = "names.jsonl"
ROAD_PREFIX = "VIAL_"
REVERSE_FIELDS = ("type", "address", "portalNumber")
CREDIT = "CC BY 4.0 scne.es"


def page_url(offset: int, limit: int = LIMIT) -> str:
    return f"{ITEMS}?" + urllib.parse.urlencode({"f": "json", "limit": limit, "offset": offset})


def next_url(page: dict) -> str | None:
    """The page's `next` link, asking for JSON (the API leaves `f` out of it)."""
    href = next((l["href"] for l in page.get("links", []) if l.get("rel") == "next"), None)
    if href is None:
        return None
    parts = urllib.parse.urlsplit(href)
    query = dict(urllib.parse.parse_qsl(parts.query))
    query.setdefault("f", "json")
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def offset_of(url: str) -> int:
    return int(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)).get("offset", 0))


def trim_post(feature: dict) -> list | None:
    """[road id, whole km, lon, lat] of a road post; None for a railway post."""
    if not str(feature.get("id", "")).startswith(ROAD_PREFIX):
        return None
    p = feature["properties"]
    lon, lat = feature["geometry"]["coordinates"][:2]
    return [p["localid_vial"], int(p["numero"]), round(lon, 5), round(lat, 5)]


def assemble(get, limit: int = LIMIT, sub: int = SUB_LIMIT) -> tuple[dict, list[list]]:
    """(header, road posts) of every page, `get(url)` answering each: the first page, then each page's `next` link.

    The API returns some pages short (on 4 Dec 2026, 3,987 posts missing from the first four pages of 10,000, where
    the railway posts come first; asked again the same posts are missing). A short page is asked again in pages of
    `sub`; a short one of those is accepted only when the posts it does return hold no road post, as the API orders
    posts by type: what is missing is then taken to be railway posts, though nobody has seen them. Otherwise, or when
    the pages do not reach `numberMatched`, it fails, so a road post is never lost silently. The header keeps the total
    the API matched and the posts it never returned (`missing`)."""
    posts, missing, url = [], 0, page_url(0, limit)
    first = get(url)
    matched, stamp, page = first["numberMatched"], first.get("timeStamp"), first
    reached = 0
    while True:
        offset = offset_of(url)
        feats = page.get("features", [])
        expected = min(limit, matched - offset)
        if len(feats) == expected:
            posts += [p for f in feats if (p := trim_post(f))]
        else:
            for o in range(offset, offset + expected, sub):
                want = min(sub, offset + expected - o)
                part = get(page_url(o, sub)).get("features", [])
                mine = [p for f in part if (p := trim_post(f))]
                if len(part) != want and (mine or len(part) > want):
                    raise RuntimeError(f"ign_hitos: the page at offset {o} holds {len(part)} posts, not {want}, "
                                       f"{len(mine)} of them road posts")
                missing += want - len(part)
                posts += mine
        reached = offset + expected
        url = next_url(page) if feats else None
        if not url or reached >= matched:
            break
        page = get(url)
    if reached != matched:
        raise RuntimeError(f"ign_hitos: the pages stop at {reached} posts, the API matched {matched}")
    return {"numberMatched": matched, "timeStamp": stamp, "roads": len(posts), "missing": missing}, posts


def candidates(posts: list[list]) -> list[list]:
    """The posts of one road to ask for its name, in order: the middle one by km, then the first, the last and the
    second (the first is often km 0, which cannot name a road on its own: `accepted`)."""
    ordered = sorted(posts, key=lambda p: p[1])
    out = []
    for p in (ordered[len(ordered) // 2], ordered[0], ordered[-1], ordered[min(1, len(ordered) - 1)]):
        if p not in out:
            out.append(p)
    return out


def accepted(answer: dict | None, numero: int) -> str | None:
    """The road's name from a reverse answer at a post of km `numero`, when the answer is that post (A392). Never at
    km 0: the geocoder answers portalNumber 0 for a plain street too, so a 0 does not show it found the post."""
    if not numero or not answer or answer.get("type") != "portal" or not answer.get("address"):
        return None
    return answer["address"].strip() if answer.get("portalNumber") == numero else None


def reverse_url(lon: float, lat: float) -> str:
    return f"{GEOCODER}reverseGeocode?" + urllib.parse.urlencode({"lon": lon, "lat": lat, "type": "portal"})


def by_road(posts: list[list]) -> dict[str, list[list]]:
    out: dict[str, list[list]] = defaultdict(list)
    for p in posts:
        out[p[0]].append(p)
    return out


class IgnHitos(JsonlRequests, Source):
    PARTIAL = "trimmed answers, one JSON line per road (ign_hitos.py)"
    info = SourceInfo(
        id="ign_hitos",
        title="Kilometre posts of the road network, with each road's name",
        publisher="Instituto Geográfico Nacional / CNIG (Red de Transporte; CartoCiudad)",
        homepage="https://api-features.idee.es/collections/markerpost",
        license=f"{CREDIT} (posts); {CARTOCIUDAD_CREDIT} (names)",
        description="Every road kilometre post of the IGN's transport network (INSPIRE MarkerPost, OGC API Features): "
        "its road, its whole km and where it stands. Each road's name comes from CartoCiudad's reverse geocoder at one "
        "of its posts, kept only when the answer gives that post's own km and that km is not 0.",
        used_for=["«Accidentes con animales» lens: each accident placed at its road and km"],
    )

    def _get_json(self, url: str) -> dict:
        return json.loads(self._get(url))

    def _fetch_posts(self, force: bool) -> list[list]:
        path = self.raw_dir / POSTS_FILE
        if path.exists() and not force:
            return read_jsonl(path)[1:]
        if self.offline:
            raise RuntimeError(f"ign_hitos: --offline and no {POSTS_FILE}")

        def get(url: str) -> dict:
            page = self._get_json(url)
            print(f"      offset {offset_of(url)}: {len(page.get('features', []))} posts", flush=True)
            return page

        head, posts = assemble(get)
        tmp = path.with_suffix(".jsonl.part")
        tmp.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            for rec in [head, *posts]:
                f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
        os.replace(tmp, path)
        self._record(POSTS_FILE, ITEMS)
        print(f"    {len(posts)} road posts of {head['numberMatched']} posts")
        return posts

    def fetch(self, force=False):
        posts = self._fetch_posts(force)
        names_path = self.raw_dir / NAMES_FILE
        if force:
            self.discard(NAMES_FILE)
        roads = by_road(posts)
        done = {r["v"] for r in read_jsonl(names_path)}
        todo = sorted(set(roads) - done)
        if not todo:
            return
        if self.offline:
            print(f"    --offline: {len(todo)} roads without a name request")
            return

        def name(road: str) -> bool:
            tried, found = [], None
            for _, numero, lon, lat in candidates(roads[road]):
                try:
                    a = trim_geocode(self._get(reverse_url(lon, lat)), "find", REVERSE_FIELDS)
                except (urllib.error.HTTPError, *FETCH_ERRORS) as exc:
                    print(f"      ! {road} km {numero}: {exc}")
                    return False
                tried.append([numero, (a or {}).get("address"), (a or {}).get("portalNumber")])
                if found := accepted(a, numero):
                    break
            self._append(names_path, {"v": road, "name": found, "tried": tried})
            return True

        print(f"    reverse geocoder: {len(todo)} roads")
        try:
            self._run(todo, name, "names")
        finally:
            self._record(NAMES_FILE, GEOCODER + "reverseGeocode")

    def process(self):
        lines = read_jsonl(self.raw_dir / POSTS_FILE)
        if not lines:
            raise RuntimeError("ign_hitos: nothing cached; run fetch ign_hitos --country es")
        head, posts = lines[0], lines[1:]
        if head.get("roads") != len(posts):
            raise RuntimeError(f"ign_hitos: {POSTS_FILE} has {len(posts)} posts, its header says {head.get('roads')}")
        names = {r["v"]: r["name"] for r in read_jsonl(self.raw_dir / NAMES_FILE)}
        roads = by_road(posts)
        asked = set(roads) & set(names)
        named = {v for v in asked if names[v]}
        out = [[names[p[0]], *p[1:]] for p in posts if p[0] in named]
        return {
            "vintage": f"IGN, {str(head.get('timeStamp') or '')[:10]}",
            "_files": [POSTS_FILE, NAMES_FILE],
            "retrieved": str(head.get("timeStamp") or "")[:10],
            "matched": head["numberMatched"], "roads": len(roads), "named_roads": len(named),
            "unnamed_roads": len(asked - named), "unasked_roads": len(set(roads) - asked),
            "posts": out,
        }

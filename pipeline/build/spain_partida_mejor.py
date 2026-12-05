"""partida_mejor.json: the best «Tres ciudades» game the search finds in each community and in all of Spain, the
reference a finished game is compared with at its end (web/js/ext/game/nota.js; DECISIONS A208, A209, E508-E510).

The search is web/js/ext/game/mejor.js, run here in node on the site's own data (pipeline/build/node_site.py): it
plays games only through partida.js, the rules the tab plays, so no rule of the game is written twice (A208). Each
reference is kept as a game code (A131) with its score: a community's, a daily game of a day of that community, so it
grows inside it as the daily game does (A446); the free game's, a free game. The browser plays the code again, so a
change of rules or data that is not rebuilt shows up here (check) and in tests/test_partida_mejor_js.py, never as a
wrong figure on screen. The file has no texts: its language overlays are empty.

No new source (F204): it reads only partida.json and the files «Tres ciudades» already reads.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.paths import ROOT
from ..core.store import read_web, write_web
from ..countries import active
from ..sources.es.provinces import COMMUNITIES
from . import node_site

REQUIRES = ["partida.json", "habitantes.json", "lenses.json", "wonders.json", "world.json", "cities.json", "states.json",
            "nation.json", "resources.json"]
FILE = "partida_mejor.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
FREE = "free"  # the key of the free game's reference: all of Spain
GAME_JS = ROOT / "web" / "js" / "ext" / "game"
PARTIDA_JS = GAME_JS / "partida.js"
# Ceuta (18) and Melilla (19) have one land hex each, too little for three cities: partida.js leaves them out of its
# REGIONS, the communities a daily game can fall on.
TOO_SMALL = ("18", "19")
REGIONS = tuple(c for c in sorted(COMMUNITIES) if c not in TOO_SMALL)

CELL_DIGITS = 3  # partida.js: a cell in base 36
CODE = re.compile(r"^([A-Za-z0-9]+)-([0-9a-z]+)-(d[1-9]\d*|l)(?:-([0-9a-z.]*))?$")  # partida.js CODE (A131)
MOVE = re.compile(rf"^([fabc])([0-9a-z]{{{CELL_DIGITS}}})$")
TURNS = 10
CITIES = 3

SEARCH = """
const M = await import('./web/js/ext/game/mejor.js');
const best = {};
for (const reg of [...P.REGIONS, null]) {
  const b = M.bestGame(d, reg);
  best[reg ?? 'free'] = { code: b.code, total: b.total, sites: b.game.cities.map((c) => c.name) };
}
out({ id: d.id, rules: P.VERSION, best });
"""

# Every module the search loads (node_site.scripts): a change to any of them rebuilds the file.
SCRIPTS = tuple(node_site.scripts(node_site.PARTIDA + SEARCH))


def rules_version(src: str | None = None) -> str:
    """partida.js's VERSION, the rules and code format a reference was played with."""
    m = re.search(r'export const VERSION = "([^"]+)"', src if src is not None else PARTIDA_JS.read_text(encoding="utf-8"))
    if not m:
        raise ValueError("partida.js: no VERSION")
    return m.group(1)


def founders(code: str) -> tuple[list[int] | None, str | None]:
    """(the founding cells of a reference's code, None) or (None, what is wrong with its moves): the first turn must
    open with three foundations and no later move may found."""
    m = CODE.match(code)
    turns = m.group(4).split(".") if m and m.group(4) else []
    if not turns or len(turns) > TURNS:
        return None, f"{len(turns)} turns"
    moves = []
    for k, seg in enumerate(turns):
        if len(seg) % (CELL_DIGITS + 1):
            return None, f"turn {k + 1} is not whole moves"
        for p in range(0, len(seg), CELL_DIGITS + 1):
            mv = MOVE.match(seg[p:p + CELL_DIGITS + 1])
            if not mv:
                return None, f"turn {k + 1}: a move that is not one"
            moves.append((k, mv.group(1), int(mv.group(2), 36)))
    found = [(k, n) for n, (k, kind, _) in enumerate(moves) if kind == "f"]
    if [k for k, _ in found] != [0] * CITIES or [n for _, n in found] != list(range(CITIES)):
        return None, "the first turn is not three foundations"
    return [cell for _, _, cell in moves[:CITIES]], None


def problems(doc: dict, game_id: str, rules: str, owner: list[int], states: list[dict]) -> list[str]:
    """What is wrong with a partida_mejor.json against partida.json's id, partida.js's VERSION, world.json's owner and
    states.json (empty when nothing is)."""
    out = []
    if doc.get("id") != game_id:
        out.append(f"id {doc.get('id')} is not partida.json's ({game_id}): rebuild it")
    if doc.get("rules") != rules:
        out.append(f"rules {doc.get('rules')} are not partida.js's ({rules}): rebuild it")
    best = doc.get("best") or {}
    want = {*REGIONS, FREE}
    if set(best) != want:
        out.append(f"keys: missing {sorted(want - set(best))}, extra {sorted(set(best) - want)}")
    for key in sorted(set(best) & want):
        ref = best[key] or {}
        code, total = str(ref.get("code", "")), ref.get("total")
        m = CODE.match(code)
        if not m:
            out.append(f"{key}: not a game code")
            continue
        mode = "l" if key == FREE else "d<day>"  # which day is its community is partida.js's (tests/test_partida_mejor_js.py)
        if (m.group(1), m.group(2)) != (rules, game_id) or (m.group(3) == "l") != (key == FREE):
            out.append(f"{key}: a code of rules {m.group(1)}, id {m.group(2)}, mode {m.group(3)}; want {rules}, {game_id}, {mode}")
        cells, err = founders(code)
        if err:
            out.append(f"{key}: {err}")
        for c in cells or []:
            if not 0 <= c < len(owner) or owner[c] < 0:
                out.append(f"{key}: founding hex {c} is not land")
            elif key != FREE and (states[owner[c]].get("community") or {}).get("code") != key:
                out.append(f"{key}: founding hex {c} is outside the community")
        if not isinstance(total, int) or isinstance(total, bool) or total <= 0:
            out.append(f"{key}: total {total!r} is not a whole number above zero")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """partida_mejor.json, on a map that has it: made on partida.json's data and partida.js's rules, one reference per
    community (a daily game code) and the free game's (a free one), each with its three cities founded in turn 1 on land
    of its community and a score above zero. That the codes replay to their totals is tests/test_partida_mejor_js.py's (it
    needs node)."""
    web = Path(web_dir)
    path = web / FILE
    if not path.exists():
        return []
    doc = json.loads(path.read_text(encoding="utf-8"))
    world = read_web(web, "world.json")
    bad = problems(doc, read_web(web, "partida.json")["id"], rules_version(), world["owner"], read_web(web, "states.json"))
    if bad:
        return [("FAIL", f"{FILE}: {m}") for m in bad]
    totals = {k: v["total"] for k, v in doc["best"].items() if k != FREE}
    lo, hi = min(totals, key=totals.get), max(totals, key=totals.get)
    return [("PASS", f"{FILE}: {len(REGIONS)} communities and the free game, rules {doc['rules']}, id {doc['id']}; "
                     f"references from {totals[lo]:,} points ({lo}) to {totals[hi]:,} ({hi}), all of Spain "
                     f"{doc['best'][FREE]['total']:,}")]


def build() -> None:
    if not node_site.NODE:
        raise RuntimeError(f"{FILE} needs node to run web/js/ext/game/mejor.js: install node (the one the tests use) "
                           "and build again")
    got = node_site.run(SEARCH, "es", active().web_data_dir, node_site.PARTIDA)
    for key in (*REGIONS, FREE):
        ref = got["best"][key]
        print(f"    {key}: {ref['total']:,} points · {', '.join(ref['sites'])}")
    write_web(FILE, {"version": VERSION, "id": got["id"], "rules": got["rules"],
                     "best": {k: {"code": v["code"], "total": v["total"]} for k, v in sorted(got["best"].items())}})

"""Every place in the repo that states the 10 km grid or its cell count (a git grep of the patterns below), sorted
into code, copy, test or doc, and into wrong at 5 km or harmless, plus the size-blind code constants the grep cannot
see (LOD tiers and other thresholds on Rpx, camera.maxScale). Writes the "hardcoded" key of results.json.

The sorting is by rule (RULES, first match wins) and every hit keeps its line, so each call can be checked.

usage: python experiments/celdas-5km/hardcoded.py    (from the worktree)
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from results import update  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PATTERN = r"10 km|10km|86\.6|87 km²|25926|5\.7735|per hex|por hexágono|hex_radius|CELL_DIGITS|46,656|toString\(36\)"
SKIP = re.compile(r"^(sites/|web/data/|data/|experiments/)|\.json$|^CHANGELOG\.md$")

# (regex on the line, verdict, why). First match wins; "wrong" means the line is false or breaks on a 5 km grid.
RULES = [
    (r"Experimento de celdas de 5 km", "harmless", "this experiment's own record (A316, A317, E618, E619)"),
    (r"CELL_DIGITS = 3", "wrong", "a cell in 3 base-36 digits: 46,656 values; the 5 km grid has 102,762 cells and 8,050 "
     "land hexes past 46,655, whose codes no longer parse"),
    (r"CELL_DIGITS|toString\(36\)", "harmless", "reads CELL_DIGITS (the constant is the one to change)"),
    (r"10km[EN]|10 km MGRS|CellCode10", "harmless", "EEA/MGRS square codes: the source's own 10 km grid"),
    (r"(cuadrícula|square|UTM|EEA|atlas|IEET|BDN|grid squares)[^\n]*10 km|10 km[^\n]*(cuadrícula|square|UTM|EEA|MGRS)",
     "harmless", "the source's 10 km squares, not the map's hexes"),
    (r"hex_radius_km=5 / math\.sqrt\(3\)", "harmless", "the experiment's own change"),
    (r"far finer than a 10 km hex|metres do not matter|1,000 km", "harmless", "a tolerance far below either hex size"),
    (r"PX_PER_KM", "harmless", "a raster resolution in px per km, independent of the hex (the comment's example is 10 km)"),
    (r"\"radius\": 5\.773502691896258, \"cols\": (12|4)", "harmless", "a synthetic grid of a test fixture, whatever the country's"),
    (r"COUNTRIES\[\"es\"\]\.hex_radius_km, 10\.0", "wrong", "test pins √3·r = 10"),
    (r"COUNTRIES\[\"es\"\]\.hex_radius_km", "harmless", "reads the radius from the config"),
    (r"hex_radius_km: float|hex_radius_km=25", "harmless", "the field itself, or the US"),
    (r"25926", "wrong", "the 10 km grid's cell count"),
    (r"5\.773502691896258|5\.7735", "wrong", "the 10 km radius as a literal"),
    (r"86\.6|87 km²|~87 km|unos 87", "wrong", "the 10 km hex's area"),
    (r"10 / 3 \*\* 0\.5|10 km across; centres", "harmless", "a synthetic grid of its own in a test fixture"),
    (r"hexágonos? de 10 km|10 km hex|10 km-hex|on 10 km hexes|a 10 km hex|hexes 10 km|hex is about 10 km|Spain's grid is about a tenth|"
     r"hexes are 10 km|celda de unos 10 km|cell about 10 km|too small for a 10 km|25 per 10 km|por hexágono de 10|per 10 km hex",
     "wrong", "says the map's hexes are 10 km"),
    (r"per hex|por hexágono|per-hex", "harmless", "per hex, whatever its size (an extensive value still changes meaning: see quality)"),
    (r"10 km", "harmless", "a distance or a threshold that is not the hex size"),
]


def classify(path: str) -> str:
    if path.startswith("tests/"):
        return "test"
    if path.endswith(".md") or path.startswith("docs/"):
        return "doc"
    if "/i18n/" in path or path.endswith("texts_es.py") or path.startswith("pipeline/templates/"):
        return "copy"
    return "code"


def grep() -> list[dict]:
    out = subprocess.run(["git", "grep", "-n", "-I", "-E", PATTERN], cwd=ROOT, capture_output=True, text=True).stdout
    hits = []
    for line in out.splitlines():
        path, num, text = line.split(":", 2)
        if SKIP.search(path):
            continue
        verdict, why = next(((v, w) for rx, v, w in RULES if re.search(rx, text, re.I)), ("harmless", "no rule"))
        kind = classify(path)
        # a string in code that the user reads (a description or a note) is copy
        if kind == "code" and re.search(r"(\"|`|')[^\"`']*(hexágono|hex)[^\"`']*(\"|`|')", text) and verdict == "wrong":
            kind = "copy"
        hits.append({"file": path, "line": int(num), "kind": kind, "verdict": verdict, "why": why, "text": text.strip()[:220]})
    return hits


# Thresholds in css px of a hex (Rpx) that the grep cannot find: art and layers that switch on hex pixels, not on map
# scale (E12 moved only the banners to map scale). At a given km-per-px a 5 km hex has half the Rpx.
def rpx_thresholds() -> dict:
    out = subprocess.run(["git", "grep", "-n", "-E", r"Rpx *(<|>)=? *[0-9]+", "--", "web/js"], cwd=ROOT,
                         capture_output=True, text=True).stdout.splitlines()
    files = Counter(l.split(":", 1)[0] for l in out)
    return {"count": len(out), "files": dict(files.most_common())}


def camera() -> dict:
    src = (ROOT / "web/js/camera.js").read_text()
    max_scale = float(re.search(r"this\.maxScale = ([\d.]+)", src).group(1))
    lod = (ROOT / "web/js/render/art/lod.js").read_text()
    tiers = {k: int(v) for k, v in re.findall(r"(far|mid|near|close): (\d+)", re.search(r"LOD_MIN_RPX = \{[^}]*\}", lod).group(0))}
    out = {"max_scale_px_per_km": max_scale, "lod_min_rpx": tiers}
    for tag, width_km in (("base", 10.0), ("exp", 5.0)):
        r = width_km / 3 ** 0.5
        rpx = r * max_scale
        out[tag] = {"radius_km": round(r, 4), "max_rpx": round(rpx, 2),
                    "highest_tier": max((t for t, lo in tiers.items() if rpx >= lo), key=lambda t: tiers[t])}
    return out


# State that outlives a page load or travels in a link, and whether a new grid breaks it. Each finding names the
# line that shows it (a regex that must match once in the file), so a moved line fails loudly instead of lying.
PERSISTED = [
    ("web/js/ext/game/index.js", r"guesses: \(today\?\.guesses \|\| \[\]\)\.filter\(isLand\)",
     "breaks", "the day's saved guesses (localStorage `<product>.game`, gameStore.js) are cell indices; after a grid change "
     "they point at other hexes. isLand drops only the ones that fall in the sea"),
    ("web/js/ext/game/puzzle.js", r"export const savedGame = ",
     "breaks", "today's saved game is kept when day and answer cell match; the answer cell of the same day is a different "
     "index on a new grid, so today's progress is lost, and an older day's entries keep stale indices"),
    ("web/js/ext/explore/model.js", r"const key = `\$\{grid\.cols\}x\$\{grid\.rows\}:\$\{land\.length\}`",
     "safe", "the explore bitmap is keyed by the grid (cols x rows : land hexes); a saved set of another grid is dropped "
     "(the player loses what was revealed, but nothing wrong is shown)"),
    ("web/js/ext/explore/model.js", r"export const MAX_RADIUS = 8;",
     "degrades", "the reveal is capped at 8 rings (217 hexes); the comment's 3.7 % of Spain is about 0.9 % on 23,363 land "
     "hexes, so a reveal zoomed far out clears a quarter of the area it did"),
    ("web/js/app/urlstate.js", r"Shareable URL state:",
     "safe", "share links carry a lens id, a city id, a state code and a centre in map km with a zoom relative to the home "
     "fit, not cell indices; extension keys carry names, years or election ids (embalse, elecciones, sismo_corte). "
     "«Tres ciudades» is the exception: see partida.js below"),
    ("web/js/ext/game/partida.js", r"^export function resumeGame\(",
     "breaks", "«Tres ciudades» keeps the game under way in localStorage as a game code, and #partida=<code> shares one; "
     "the moves are cell indices in CELL_DIGITS (3) base-36 digits and the code has no grid key. On the 5 km grid a "
     "cell of 46,656 or more makes a 4-character move, decode() answers 'format', the link says it cannot read the game "
     "and resumeGame() starts a new game without a word. A code saved on the 10 km grid would replay on other hexes"),
    ("web/js/ext/ahora/index.js", r"const PX_PER_KM = 0\.5;",
     "degrades", "raster resolution in px per km: a 5 km hex is 2.5 px across, so the smoothing blurs neighbouring hexes "
     "together; the comment says 10 km"),
    ("web/js/ext/explore/fog.js", r"const PX_PER_KM = 2;", "comment", "fog raster: a 5 km hex is 10 px across; only the comment is wrong"),
    ("web/js/ext/eclipses/shadow.js", r"const PX_PER_KM = 1\.5;", "comment", "eclipse shadow raster: a 5 km hex is 7.5 px; only the comment is wrong"),
]


def persisted() -> list[dict]:
    out = []
    for path, rx, verdict, why in PERSISTED:
        lines = (ROOT / path).read_text().splitlines()
        nums = [k + 1 for k, line in enumerate(lines) if re.search(rx, line)]
        if len(nums) != 1:
            raise SystemExit(f"persisted: {path} /{rx}/ matched {len(nums)} lines")
        out.append({"file": path, "line": nums[0], "verdict": verdict, "why": why, "text": lines[nums[0] - 1].strip()[:220]})
    return out


def main() -> None:
    hits = grep()
    summary = Counter((h["kind"], h["verdict"]) for h in hits)
    update("hardcoded", {"pattern": PATTERN, "hits": len(hits),
                         "summary": {f"{k}/{v}": n for (k, v), n in sorted(summary.items())},
                         "wrong": [h for h in hits if h["verdict"] == "wrong"],
                         "all": hits, "rpx_thresholds": rpx_thresholds(), "camera": camera(),
                         "persisted": persisted()})
    for (k, v), n in sorted(summary.items()):
        print(f"{k:5} {v:9} {n}")
    for h in hits:
        if h["verdict"] == "wrong":
            print(f"  {h['kind']:5} {h['file']}:{h['line']}  {h['text'][:110]}")
    print(rpx_thresholds()["count"], "Rpx thresholds;", camera())


if __name__ == "__main__":
    main()

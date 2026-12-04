"""Every FAIL and WARN of `check --country es` on both versions, split into its clauses and sorted by rule (first match
wins) into: (a) a size budget, (b) a pinned hex or an EXPLAINED or FOLDED list (a migration chore), (c) a real data
effect of the scale, (d) a bug the scale exposes, (p) an artifact of this branch's measurement patch in
spain_elecciones.py. A clause no rule names is "?" and is printed: the count must be 0. Writes the "check" key of
results.json.

usage: python experiments/celdas-5km/checks.py <check log base> <check log 5 km>
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from results import update  # noqa: E402

RULES = [
    (r"next to the sea more than", "d", "the check counts a land hex as shore when a neighbour has owner WATER; at 5 km "
     "16 reservoir hexes (Entrepeñas-Buendía, Valdecañas, Alcántara, García de Sola) become LAKE hexes with owner WATER, "
     "so the land around them is taken for shore. sea_hex() and foreign_coast in the build make the same test; every "
     "sea test in spain_playa.py should test water OCEAN or COAST"),
    (r"turn 1 is not whole moves", "d", "partida.js writes a cell in 3 base-36 digits (46,656 values) and "
     "spain_partida_mejor.py mirrors it; 8,050 of the 23,363 land hexes of the 5 km grid have an index of 46,656 or more, "
     "so a reference founded there has a 4-character cell and its code does not parse"),
    (r"gzipped|MB, over|kB, over|budget", "a", "a size budget"),
    (r"EXPLAINED|FOLDED|is not on the hex of", "b", "a list or a placement pinned to the 10 km hexes"),
    (r"without wind|without irradiation|without a PGA", "c", "a 5 km hex can fall between the source's grid points "
     "or off its coverage (coast, reservoir edges)"),
    (r"a share where the election", "p", "the measurement patch nulls the winner of the hexes won by candidacies with no "
     "row in partidos.csv and leaves their shares, so the file has shares where the election has no result"),
    (r"turnout of 0 or less", "c", "source: municipalities with 0 voters in the Ministry file, exposed by the scale "
     "(Enciso, 26058, census 145 in 1986-06; Arce, 31028, census 255 in 1996-03). At 10 km they are averaged with their "
     "neighbours; a 5 km hex can be the municipality alone, so its turnout is 0.0"),
    (r"residuals' r strays", "c", "the correlation of per-hex values moves with the number of hexes"),
    (r"province normals|hex mean of the points' ratios", "c", "a 0.05° grid averaged over a smaller hex"),
    (r"places tie at|every character has 2 lines", "c", "more hexes make ties at the top of a ranking (47 forest hexes at 100 %)"),
]


def clauses(log: str) -> list[tuple[str, str, str]]:
    out = []
    for line in log.splitlines():
        m = re.match(r"\s*(FAIL|WARN)\s+(\S+?):\s+(.*)$", line)
        if not m:
            continue
        level, check, body = m.groups()
        parts = [p.strip() for p in re.split(r"; (?=\S+\.json:|\d+ \w|[A-Z]|FOLDED)", body)] if level == "FAIL" else [body]
        out += [(level, check, p) for p in parts if p]
    return out


def classify(log: str) -> list[dict]:
    rows = []
    for level, check, text in clauses(log):
        cls, why = next(((c, w) for rx, c, w in RULES if re.search(rx, text)), ("?", "no rule"))
        rows.append({"level": level, "check": check, "class": cls, "why": why, "text": text[:300]})
    return rows


def main(base: Path, exp: Path) -> None:
    out = {}
    for tag, path in (("base", base), ("exp", exp)):
        log = path.read_text()
        rows = classify(log)
        out[tag] = {"fail_lines": len(re.findall(r"^\s*FAIL\b", log, re.M)), "warn_lines": len(re.findall(r"^\s*WARN\b", log, re.M)),
                    "by_class": dict(sorted(Counter(f"{r['level']}/{r['class']}" for r in rows).items())), "items": rows}
        print(tag, out[tag]["fail_lines"], "FAIL lines,", out[tag]["warn_lines"], "WARN lines", out[tag]["by_class"])
    out["classes"] = {"a": "size budget", "b": "pinned hex or list (migration chore)", "c": "real data effect of the scale",
                      "d": "bug exposed by the scale", "p": "artifact of the measurement patch"}
    out["playa_latent_at_10km"] = ("yes, latent: the same rule runs at 10 km, where no Spanish land hex touches a LAKE hex "
                                   "(0 lake hexes with owner WATER in Spain), so it never fires; build numbers do not change "
                                   "(coast 5,795 km at 10 km, 5,790 km at 5 km)")
    update("check", out)
    unknown = [r for tag in ("base", "exp") for r in out[tag]["items"] if r["class"] == "?"]
    if unknown:
        print("NO RULE:", unknown)
    for r in out["exp"]["items"]:
        print(f"  {r['level']} ({r['class']}) {r['check']}: {r['text'][:110]}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

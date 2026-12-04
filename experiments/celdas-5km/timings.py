"""Build, check and package times of the two versions, from the logs of `/usr/bin/time -l uv run python -m pipeline
build|check|package --country es` (build with --force --offline) run one after the other. Writes the "timings" and
"grid" keys of results.json.

usage: python experiments/celdas-5km/timings.py <log folder>
  The folder holds build-<v>-r<n>.log, check-<v>-r<n>.log, package-<v>-r<n>.log and uptime-<step>-<v>-r<n>.txt for
  v in base, 5km (runrounds.sh), or the same names without -r<n> for a single round. Medians go to results.json.
"""

from __future__ import annotations

import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from results import update  # noqa: E402

VERSIONS = ("base", "5km")
FLAG_RATIO = 4.0


def builders(log: str) -> dict[str, float]:
    """{builder: seconds} from the `[build] <name>` / `done in Xs` pairs."""
    out, name = {}, None
    for line in log.splitlines():
        if m := re.match(r"\[build\] (\S+)$", line):
            name = m.group(1)
        elif (m := re.match(r"\s+done in ([\d.]+)s$", line)) and name:
            out[name] = float(m.group(1))
            name = None
    return out


def usage(log: str) -> dict:
    """Wall time and peak RSS from /usr/bin/time -l (macOS), and the exit line the run script appends."""
    real = re.search(r"^\s*([\d.,]+) real", log, re.M)  # the locale may write a decimal comma
    cpu = re.search(r"^\s*[\d.,]+ real\s+([\d.,]+) user\s+([\d.,]+) sys", log, re.M)
    rss = re.search(r"(\d+)\s+maximum resident set size", log)
    code = re.search(r"^exit (\d+)$", log, re.M)
    num = lambda x: float(x.replace(",", "."))  # noqa: E731
    # user + sys CPU seconds: the work itself, much less sensitive than wall time to other jobs on the machine
    return {"wall_s": num(real.group(1)) if real else None, "cpu_s": round(num(cpu.group(1)) + num(cpu.group(2)), 1) if cpu else None,
            "peak_rss_bytes": int(rss.group(1)) if rss else None,
            "exit": int(code.group(1)) if code else None}


def grid(log: str) -> dict | None:
    m = re.search(r"grid (\d+)×(\d+) = (\d+) hexes of ([\d.]+) km", log)
    return m and {"cols": int(m.group(1)), "rows": int(m.group(2)), "cells": int(m.group(3)), "radius_km": float(m.group(4))}


def load1(uptime: str) -> float | None:
    """The 1-minute load average from an `uptime` line (the locale may write decimal commas)."""
    m = re.search(r"load averages?: ([\d.,]+)[ ,]", uptime)
    return float(m.group(1).replace(",", ".")) if m else None


def median(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def main(folder: Path) -> None:
    """Rounds are files named <step>-<v>-r<n>.log (runrounds.sh: base, 5 km, base, 5 km); a folder of plain
    <step>-<v>.log files is one round."""
    read = lambda name: (folder / name).read_text() if (folder / name).exists() else ""  # noqa: E731
    rounds = sorted({int(m.group(1)) for p in folder.glob("build-base-r*.log") if (m := re.search(r"-r(\d+)\.log$", p.name))}) or [None]
    sfx = lambda r: "" if r is None else f"-r{r}"  # noqa: E731
    per = {v: [builders(read(f"build-{v}{sfx(r)}.log")) for r in rounds] for v in VERSIONS}
    names = sorted({n for v in VERSIONS for run in per[v] for n in run})
    rows = []
    for name in names:
        a, b = (median([run.get(name) for run in per[v]]) for v in VERSIONS)
        ratio = round(b / a, 2) if a and b else None
        rows.append({"builder": name, "base_s": a, "exp_s": b, "ratio": ratio,
                     "runs": {v: [run.get(name) for run in per[v]] for v in VERSIONS},
                     "flag": bool(ratio and ratio > FLAG_RATIO and b - a > 1.0)})
    rows.sort(key=lambda r: -(r["exp_s"] or 0))
    steps = {}
    for step in ("build", "check", "package"):
        steps[step] = {}
        for v in VERSIONS:
            runs = [usage(read(f"{step}-{v}{sfx(r)}.log")) | {"round": r, "uptime": read(f"uptime-{step}-{v}{sfx(r)}.txt").strip(),
                    "load1": load1(read(f"uptime-{step}-{v}{sfx(r)}.txt"))} for r in rounds]
            steps[step][v] = {"runs": runs, "median_wall_s": median([x["wall_s"] for x in runs]),
                              "median_cpu_s": median([x["cpu_s"] for x in runs]),
                              "median_peak_rss_bytes": median([x["peak_rss_bytes"] for x in runs])}
        a, b = steps[step]["base"]["median_wall_s"], steps[step]["5km"]["median_wall_s"]
        steps[step]["ratio"] = round(b / a, 2) if a and b else None
        a, b = steps[step]["base"]["median_cpu_s"], steps[step]["5km"]["median_cpu_s"]
        steps[step]["cpu_ratio"] = round(b / a, 2) if a and b else None
    failed = {v: re.findall(r"^\S*(?:Error|Exception)\b.*$", read(f"build-{v}{sfx(rounds[-1])}.log"), re.M)[-5:] for v in VERSIONS}
    update("timings", {"rounds": [r for r in rounds if r is not None], "order": "base, 5 km, base, 5 km; each step waits for load1 < 12",
                       "builders": rows, "steps": steps,
                       "sum_builders_s": {v: median([sum(run.values()) for run in per[v]]) for v in VERSIONS},
                       "flagged_over_4x": [r["builder"] for r in rows if r["flag"]], "build_errors": failed})
    update("grid", {v: grid(read(f"build-{v}{sfx(rounds[-1])}.log")) for v in VERSIONS})
    print(f"{'builder':28} {'base':>8} {'5 km':>8} {'ratio':>6}")
    for r in rows[:25]:
        print(f"{r['builder']:28} {r['base_s'] or 0:8.1f} {r['exp_s'] or 0:8.1f} {r['ratio'] or 0:6.2f}{' !' if r['flag'] else ''}")
    for step, v in steps.items():
        print(step, {k: (x if "ratio" in k else (x["median_wall_s"], x["median_cpu_s"], [y["load1"] for y in x["runs"]])) for k, x in v.items()})


if __name__ == "__main__":
    main(Path(sys.argv[1]))

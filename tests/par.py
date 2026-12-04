"""Run the test suite in parallel, one process per test module (standard library only).

    uv run --locked python tests/par.py              # every module, longest first, on 4 workers (the team limit of heavy jobs)
    uv run --locked python tests/par.py -j 6         # six workers
    uv run --locked python tests/par.py voto game    # only modules whose name contains one of the words
    uv run --locked python tests/par.py --since main # modules touched by, or naming a file touched by, the diff from main

Each module runs as `python -m unittest <module>` from the repo root with tests/ on sys.path, so it behaves exactly as
under `unittest discover -s tests`. The durations of the last run are kept in tests/.times.json (git-ignored) to start the
slowest modules first. The exit code is 1 if any module fails; its output is printed in full, the others' only as a line.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
TIMES = TESTS / ".times.json"


def modules() -> list[str]:
    return sorted(p.stem for p in TESTS.glob("test_*.py"))


def changed_since(ref: str) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", f"{ref}...HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    dirty = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return sorted({line for line in (out + dirty).splitlines() if line})


def affected(mods: list[str], files: list[str]) -> list[str]:
    """A module is affected if it changed, or its text names a changed file by path or by its stem (min 4 chars)."""
    tests = {f"tests/{m}.py" for m in mods}
    keys = set()
    for f in files:
        p = Path(f)
        keys.add(f)
        if len(p.stem) >= 4 and p.stem not in {"index", "__init__", "README", "CHANGELOG", "DECISIONS"}:
            keys.add(p.stem)
    picked = []
    for m in mods:
        path = f"tests/{m}.py"
        if path in files:
            picked.append(m)
            continue
        text = (TESTS / f"{m}.py").read_text(encoding="utf-8", errors="replace")
        if any(k in text for k in keys):
            picked.append(m)
    shared = any(f.startswith(("tests/js_app.py", "tests/dom_shim.py", "tests/fixtures/")) for f in files)
    return mods if shared else [m for m in picked if f"tests/{m}.py" in tests]


def run(mod: str) -> tuple[str, int, float, str]:
    t = time.monotonic()
    # As under `discover -s tests`: tests/ on sys.path (modules import each other by bare name), cwd at the repo root.
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(TESTS), os.environ.get("PYTHONPATH")]))}
    p = subprocess.run([sys.executable, "-m", "unittest", mod], cwd=ROOT, env=env, capture_output=True, text=True)
    return mod, p.returncode, time.monotonic() - t, p.stdout + p.stderr


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("words", nargs="*", help="run only modules whose name contains one of these")
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--since", metavar="REF", help="only modules affected by the diff from REF (plus uncommitted changes)")
    a = ap.parse_args(argv)
    mods = modules()
    if a.words:
        mods = [m for m in mods if any(w in m for w in a.words)]
    if a.since:
        files = changed_since(a.since)
        mods = affected(mods, files)
        print(f"{len(files)} changed files -> {len(mods)} test modules")
    try:
        times = json.loads(TIMES.read_text())
    except (OSError, ValueError):
        times = {}
    mods.sort(key=lambda m: -times.get(m, 60.0))
    start, failed, tests_line = time.monotonic(), [], 0
    with ThreadPoolExecutor(a.j) as pool:
        for fut in as_completed([pool.submit(run, m) for m in mods]):
            mod, code, secs, out = fut.result()
            times[mod] = round(secs, 1)
            ran = next((line for line in out.splitlines() if line.startswith("Ran ")), "Ran ?")
            try:
                tests_line += int(ran.split()[1])
            except (IndexError, ValueError):
                pass
            if code:
                failed.append(mod)
                print(f"FAIL {mod} ({secs:.0f} s)\n{out}", flush=True)
            else:
                print(f"ok   {mod} ({secs:.0f} s, {ran[4:]})", flush=True)
    try:
        TIMES.write_text(json.dumps(times, indent=0, sort_keys=True))
    except OSError:
        pass
    total = time.monotonic() - start
    print(f"\n{len(mods)} modules, {tests_line} tests, {total:.0f} s on {a.j} workers: "
          + ("OK" if not failed else f"{len(failed)} FAILED: {' '.join(sorted(failed))}"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

"""Run the test suite in parallel, one process per test module (standard library only).

    uv run --locked python tests/par.py              # every module, longest first, on 4 workers (the team limit of heavy jobs)
    uv run --locked python tests/par.py -j 6         # six workers
    uv run --locked python tests/par.py voto game    # only modules whose name contains one of the words
    uv run --locked python tests/par.py --since main # modules touched by the diff from main (new files included), importing
                                                     # a touched Python file, or naming a touched file

Each module runs as `python -m unittest <module>` from the repo root with tests/ on sys.path, so it behaves exactly as
under `unittest discover -s tests`. The durations of the last run are kept in tests/.times.json (git-ignored) to start the
slowest modules first. The exit code is 1 if any module fails; its output is printed in full, the others' only as a line.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
TIMES = TESTS / ".times.json"


def modules() -> list[str]:
    return sorted(p.stem for p in TESTS.glob("test_*.py"))


def changed_since(ref: str) -> list[str]:
    """Files changed from REF to HEAD, plus uncommitted changes, plus new files git does not track yet."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    out = git("diff", "--name-only", f"{ref}...HEAD") + git("diff", "--name-only", "HEAD")
    out += git("ls-files", "--others", "--exclude-standard")
    return sorted({line for line in out.splitlines() if line})


def _module_file(name: str) -> str | None:
    """Repo-relative path of a dotted module name under pipeline/ or tests/ (bare names), or None."""
    in_pipeline = name == "pipeline" or name.startswith("pipeline.")
    base = ROOT / Path(*name.split(".")) if in_pipeline else TESTS / name
    for p in (base.with_suffix(".py"), base / "__init__.py"):
        if p.is_file():
            return p.relative_to(ROOT).as_posix()
    return None


def _imports(path: str) -> set[str]:
    """Repo files a Python file imports directly: `from pkg import mod` counts as pkg.mod when that is a module."""
    file = ROOT / path
    try:
        with warnings.catch_warnings():  # a test's invalid escape in a string is its own business here
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(file.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return set()
    if path.startswith("pipeline/"):
        package = list(Path(path).parent.parts)  # the package a relative import starts from
    else:
        package = []
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                if not package:
                    continue
                anchor = package[: len(package) - node.level + 1]
                mod = ".".join(anchor + ([node.module] if node.module else []))
            else:
                mod = node.module or ""
            subs = [f"{mod}.{a.name}" for a in node.names]
            sub_files = [f for f in map(_module_file, subs) if f]
            names = [] if len(sub_files) == len(subs) else [mod]
            found.update(sub_files)
        else:
            continue
        found.update(f for f in map(_module_file, names) if f)
    found.discard(path)
    return found


def _import_closure(path: str, graph: dict[str, set[str]]) -> set[str]:
    """Every repo file a file imports, directly or through other repo files."""
    seen, todo = set(), [path]
    while todo:
        f = todo.pop()
        if f not in graph:
            graph[f] = _imports(f)
        for g in graph[f] - seen:
            seen.add(g)
            todo.append(g)
    return seen


def affected(mods: list[str], files: list[str]) -> list[str]:
    """A module is affected if it changed, if it imports a changed Python file (directly or through others), or if
    its text names a changed file by path or by its stem (min 4 chars; for CSV, JS, JSON and the like)."""
    tests = {f"tests/{m}.py" for m in mods}
    keys = set()
    for f in files:
        p = Path(f)
        keys.add(f)
        if len(p.stem) >= 4 and p.stem not in {"index", "__init__", "README", "CHANGELOG", "DECISIONS"}:
            keys.add(p.stem)
    changed_py = {f for f in files if f.endswith(".py")}
    graph: dict[str, set[str]] = {}
    picked = []
    for m in mods:
        path = f"tests/{m}.py"
        if path in files or changed_py & _import_closure(path, graph):
            picked.append(m)
            continue
        text = (TESTS / f"{m}.py").read_text(encoding="utf-8", errors="replace")
        if any(k in text for k in keys):
            picked.append(m)
    shared = any(f.startswith(("tests/js_app.py", "tests/dom_shim.py", "tests/fixtures/")) for f in files)
    return mods if shared else [m for m in picked if f"tests/{m}.py" in tests]


def summary(out: str) -> tuple[str, int, int]:
    """From unittest's output: the `Ran N tests in T` text after "Ran ", N, and the skips its status line counts."""
    ran = next((line for line in out.splitlines() if line.startswith("Ran ")), "Ran ?")
    try:
        n = int(ran.split()[1])
    except (IndexError, ValueError):
        n = 0
    status = next((line for line in reversed(out.splitlines()) if line.startswith(("OK", "FAILED"))), "")
    m = re.search(r"skipped=(\d+)", status)
    return ran[4:], n, int(m.group(1)) if m else 0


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
    start, failed, tests_line, skipped = time.monotonic(), [], 0, 0
    with ThreadPoolExecutor(a.j) as pool:
        for fut in as_completed([pool.submit(run, m) for m in mods]):
            mod, code, secs, out = fut.result()
            times[mod] = round(secs, 1)
            ran, n, skips = summary(out)
            tests_line += n
            skipped += skips
            if code:
                failed.append(mod)
                print(f"FAIL {mod} ({secs:.0f} s)\n{out}", flush=True)
            else:
                print(f"ok   {mod} ({secs:.0f} s, {ran}" + (f", {skips} skipped" if skips else "") + ")", flush=True)
    try:
        TIMES.write_text(json.dumps(times, indent=0, sort_keys=True))
    except OSError:
        pass
    total = time.monotonic() - start
    print(f"\n{len(mods)} modules, {tests_line} tests ({skipped} skipped), {total:.0f} s on {a.j} workers: "
          + ("OK" if not failed else f"{len(failed)} FAILED: {' '.join(sorted(failed))}"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

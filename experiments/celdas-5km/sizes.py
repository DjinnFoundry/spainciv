"""Sizes of every file of sites/es/data in two worktrees (main at 10 km, the experiment at 5 km): raw, gzip -9 and
brotli -q 11, the growth of each file and its group (per hex, per feature, mixed), plus dist/spainciv, spainciv.zip
and the Unciv files that `package` makes. Writes the "sizes" key of results.json.

usage: python experiments/celdas-5km/sizes.py <base worktree> <5 km worktree>
"""

from __future__ import annotations

import gzip
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from results import update  # noqa: E402

MIB = 1024 * 1024
CF_FILE_LIMIT = 25 * MIB  # Cloudflare Pages: 25 MiB per file (developers.cloudflare.com/pages/platform/limits/)
CF_FILE_COUNT = 20_000  # Cloudflare Pages: files per site on the free plan (same page)
# The data a first visit fetches before the first map frame (main.js: the Promise.all of main(), then EAGER_DATA)
FIRST_LOAD = ["world", "cities", "nation", "lenses", "sources", "resources", "states", "infrastructure", "military",
              "wonders", "trade"]
REPORT_OVER = 20 * MIB
BROTLI = shutil.which("brotli") or "/opt/homebrew/bin/brotli"


def brotli_size(path: Path) -> int:
    out = subprocess.run([BROTLI, "-q", "11", "-c", str(path)], capture_output=True, check=True)
    return len(out.stdout)


def measure(path: Path) -> dict:
    body = path.read_bytes()
    return {"raw": len(body), "gz": len(gzip.compress(body, 9)), "br": brotli_size(path)}


def tree(root: Path) -> dict[str, dict]:
    files = sorted(p for p in root.rglob("*") if p.is_file())
    with ThreadPoolExecutor(8) as ex:
        sizes = list(ex.map(measure, files))
    return {p.relative_to(root).as_posix(): s for p, s in zip(files, sizes)}


def group(ratio: float | None) -> str:
    """Per-hex payloads grow about 4×, per-feature ones stay; the rest is mixed."""
    if ratio is None:
        return "new"
    if ratio >= 3.0:
        return "per_hex"
    if ratio <= 1.25:
        return "per_feature"
    return "mixed"


def layers(sizes: dict[str, dict]) -> dict:
    """Bytes per layer of the data folder: world.json, lenses.json and its overlay, the lazy lens files (lenses/),
    the rest per builder file (and its .en overlay)."""
    out: dict[str, dict] = {}
    for name, sz in sizes.items():
        if name.startswith("lenses/"):
            key = "lens_files_lazy"
        elif name in ("world.json", "world.en.json"):
            key = "world"
        elif name in ("lenses.json", "lenses.en.json"):
            key = "lenses_json"
        else:
            key = "feature:" + name.split("/")[0].split(".")[0]
        row = out.setdefault(key, {"files": 0, "raw": 0, "gz": 0, "br": 0})
        row["files"] += 1
        for k in ("raw", "gz", "br"):
            row[k] += sz[k]
    return out


def first_load(sizes: dict[str, dict], dist: Path) -> dict:
    """The data files of the first map frame (Spanish page, so no .en overlays), and index.html plus every JS module
    of dist/ as an upper bound of the code (identical in both versions)."""
    data = {n: sizes[f"{n}.json"] for n in FIRST_LOAD if f"{n}.json" in sizes}
    code = [dist / "index.html", *sorted((dist / "js").rglob("*.js")), *sorted((dist / "css").rglob("*.css"))]
    code_sz = [measure(p) for p in code if p.exists()]
    tot = lambda xs: {k: sum(x[k] for x in xs) for k in ("raw", "gz", "br")}  # noqa: E731
    return {"data": tot(list(data.values())), "data_files": {k: v for k, v in data.items()},
            "code_upper_bound": tot(code_sz) | {"files": len(code_sz)}}


def totals(sizes: dict[str, dict]) -> dict:
    return {k: sum(s[k] for s in sizes.values()) for k in ("raw", "gz", "br")} | {"files": len(sizes)}


def main(base: Path, exp: Path) -> None:
    a, b = tree(base / "sites/es/data"), tree(exp / "sites/es/data")
    rows = []
    for name in sorted(set(a) | set(b)):
        sa, sb = a.get(name), b.get(name)
        ratio = sb["raw"] / sa["raw"] if sa and sb and sa["raw"] else None
        rows.append({"file": name, "base": sa, "exp": sb, "ratio": None if ratio is None else round(ratio, 3),
                     "growth_raw": (sb["raw"] if sb else 0) - (sa["raw"] if sa else 0), "group": group(ratio)})
    by_group: dict[str, dict] = {}
    for r in rows:
        g = by_group.setdefault(r["group"], {"files": 0, "base_raw": 0, "exp_raw": 0, "base_gz": 0, "exp_gz": 0})
        g["files"] += 1
        for v in ("base", "exp"):
            if r[v]:
                g[f"{v}_raw"] += r[v]["raw"]
                g[f"{v}_gz"] += r[v]["gz"]
    # one gzip stream of the whole data folder (what a full download costs with no per-file overhead)
    def stream(root: Path) -> int:
        tar = subprocess.run(["tar", "-cf", "-", "-C", str(root), "."], capture_output=True, check=True).stdout
        return len(gzip.compress(tar, 6))

    packaged = {}
    for tag, wt in (("base", base), ("exp", exp)):
        dist = wt / "dist/spainciv"
        z = wt / "spainciv.zip"
        unciv = sorted(p for p in dist.rglob("*") if p.is_file() and "unciv" in p.as_posix().lower()) if dist.exists() else []
        big = sorted(((p.relative_to(dist).as_posix(), p.stat().st_size) for p in dist.rglob("*") if p.is_file()
                      and p.stat().st_size > REPORT_OVER), key=lambda x: -x[1]) if dist.exists() else []
        files = [p for p in dist.rglob("*") if p.is_file()] if dist.exists() else []
        largest = max(files, key=lambda p: p.stat().st_size) if files else None
        packaged[tag] = {
            "largest_file": largest and [largest.relative_to(dist).as_posix(), largest.stat().st_size],
            "cloudflare_pages": {"file_limit_bytes": CF_FILE_LIMIT, "file_count_limit": CF_FILE_COUNT,
                                 "files_ok": len(files) <= CF_FILE_COUNT,
                                 "largest_ok": bool(largest) and largest.stat().st_size <= CF_FILE_LIMIT},
            "first_load": first_load(a if tag == "base" else b, dist) if dist.exists() else None,
            "dist_raw": sum(p.stat().st_size for p in dist.rglob("*") if p.is_file()) if dist.exists() else None,
            "dist_files": sum(1 for p in dist.rglob("*") if p.is_file()) if dist.exists() else None,
            "zip": z.stat().st_size if z.exists() else None,
            "unciv": {p.relative_to(dist).as_posix(): p.stat().st_size for p in unciv},
            "over_20MiB": big,
            "over_25MiB": [x for x in big if x[1] > CF_FILE_LIMIT],
            "data_gzip_stream": stream(wt / "sites/es/data"),
        }
    top = sorted(rows, key=lambda r: -r["growth_raw"])[:30]
    update("sizes", {
        "totals": {"base": totals(a), "exp": totals(b)},
        "groups": by_group,
        "layers": {"base": layers(a), "exp": layers(b)},
        "top30_growth": [{k: r[k] for k in ("file", "ratio", "growth_raw", "group")} | {
            "base_raw": r["base"] and r["base"]["raw"], "exp_raw": r["exp"] and r["exp"]["raw"],
            "base_gz": r["base"] and r["base"]["gz"], "exp_gz": r["exp"] and r["exp"]["gz"]} for r in top],
        "files": rows,
        "packaged": packaged,
    })
    t = (totals(a), totals(b))
    print(f"data: {t[0]['raw'] / MIB:.1f} → {t[1]['raw'] / MIB:.1f} MiB raw, {t[0]['gz'] / MIB:.1f} → {t[1]['gz'] / MIB:.1f} MiB gz")
    for g, v in sorted(by_group.items()):
        print(f"  {g:12} {v['files']:4} files  {v['base_raw'] / MIB:7.1f} → {v['exp_raw'] / MIB:7.1f} MiB")
    for r in top[:10]:
        print(f"  {r['file']:45} ×{r['ratio']}  +{r['growth_raw'] / MIB:.2f} MiB")
    for tag, p in packaged.items():
        print(tag, {k: v for k, v in p.items() if k != "unciv"})


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

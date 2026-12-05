"""lenses.json and the lens files whose values load when the browser first needs them (DECISIONS A178-A180).

lenses.json loads with the map, so everything in it is paid on every visit. A country with `lens_files`
(countries.base.LensFiles) writes the values of each big lens to data/lenses/<id>.json, `{"values": [...]}`, and the
lens in lenses.json says `"values_from": "lenses/<id>"` in their place; the browser fetches the file the first time
something reads the lens (web/js/app/lensValues.js). The rule is data: a lens goes to its own file when its values
take more than `min_gzip` bytes gzipped and it is not in `eager`. A lens with `values_by: "state"` keeps its one value
per state in the file too. The lens's `labels` (the indices into `names` of each hex's tooltip lines) go with the values,
`{"values": [...], "labels": [...]}`, unless another lens reads them through `labels_from`: whatever reads a lens's
lines awaits its values first. The values and labels are numbers, the same in every language, so a lens file has no
overlay; `names`, text, stay in lenses.json and its overlays.

Every builder reads lenses.json through store.read_web (load(), load_web), which puts the values back: the split is a matter of
how the site downloads, not of what the data says. A country without `lens_files` (the United States) writes
lenses.json as it always has, byte for byte.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from ..core import lang
from ..core.store import FILE_LIMIT, LENSES, atomic_write_text, read_web, web_dir, write_web
from ..countries import active

FILE = LENSES
FOLDER = "lenses"  # data/lenses/<id>.json


def _dump(data) -> str:
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


def gzip_size(body: bytes) -> int:
    return len(gzip.compress(body, 9))


def values_gzip(values) -> int:
    """The gzipped size of a lens's values as its own file holds them."""
    return gzip_size(_dump({"values": values}).encode())


def is_lazy(lens: dict, cfg) -> bool:
    """Whether the rule of `cfg` (countries.base.LensFiles, or None) sends this lens's values to a file of its own."""
    return cfg is not None and lens["id"] not in cfg.eager and values_gzip(lens["values"]) > cfg.min_gzip


def split(doc: dict, cfg) -> tuple[dict, dict[str, dict]]:
    """(lenses.json as written, {lens id: its file, {values, labels?}} of the lenses whose values go to their own file)."""
    files: dict[str, dict] = {}
    shared = {lens.get("labels_from") for lens in doc["lenses"]}
    lenses = []
    for lens in doc["lenses"]:
        if is_lazy(lens, cfg):
            moved = {"values", *(("labels",) if "labels" in lens and lens["id"] not in shared else ())}
            files[lens["id"]] = {k: lens[k] for k in ("values", "labels") if k in moved}
            ref = f"{FOLDER}/{lens['id']}"  # in the place of values, so the keys keep their order
            lens = {("values_from" if k == "values" else k): (ref if k == "values" else v)
                    for k, v in lens.items() if k == "values" or k not in moved}
        lenses.append(lens)
    return {**doc, "lenses": lenses}, files


def write(doc: dict) -> None:
    """Write lenses.json for the active country and, when it has `lens_files`, its lens files; a lens file left over
    from an earlier build (a lens gone, or now in lenses.json) is removed, so the site never serves stale values."""
    cfg = active().lens_files
    base, files = split(doc, cfg)
    write_web(FILE, base)
    folder = web_dir() / FOLDER
    for stale in sorted(folder.glob("*.json")) if folder.exists() else []:
        if stale.stem not in files:
            stale.unlink()
    for lid, body in files.items():
        atomic_write_text(folder / f"{lid}.json", _dump(body))
    if files:
        kb = sum(gzip_size(_dump(body).encode()) for body in files.values()) / 1e3
        print(f"    → {web_dir().name}/{FOLDER}/ ({len(files)} lens files, {kb:.0f} kB gzipped)")


def load(folder: Path | None = None, texts: bool = False, optional: bool = False) -> dict | None:
    """lenses.json of `folder` (the active country's web data by default) with every lens's values, wherever they are
    stored (store.read_web); with `texts`, its texts as lang.Text in every language. None if `optional` and missing."""
    return read_web(web_dir() if folder is None else Path(folder), FILE, active().langs if texts else (), optional)


def lenses_by_id(folder: Path | None = None) -> dict[str, dict]:
    """{id: lens} of load(folder)."""
    return {lens["id"]: lens for lens in load(folder)["lenses"]}


def check(web_dir_) -> list[tuple[str, str]]:
    """The lens files of lenses.json: each one there, a list of values, within the country's `file_gzip` and
    Cloudflare's 25 MiB; none left over; no lens in lenses.json that the country's rule sends to a file; and lenses.json
    and its overlays, gzipped, within the country's `budget`. Nothing to check on a map without lens files."""
    folder = Path(web_dir_)
    path = folder / FILE
    cfg = active().lens_files
    if not path.exists():
        return []
    doc = json.loads(path.read_text(encoding="utf-8"))
    lazy = [l for l in doc.get("lenses", []) if isinstance(l, dict) and "values_from" in l]
    if cfg is None and not lazy:
        return []
    out = []
    expected = set()
    sizes = []
    for lens in lazy:
        lid, ref = lens.get("id"), lens["values_from"]
        expected.add(ref)
        if ref != f"{FOLDER}/{lid}":
            out.append(("FAIL", f"{lid}: values_from {ref!r}, expected {FOLDER}/{lid}"))
            continue
        if "values" in lens:
            out.append(("FAIL", f"{lid}: values in lenses.json and in {ref}.json"))
        f = folder / f"{ref}.json"
        if not f.exists():
            out.append(("FAIL", f"{ref}.json: missing, and lens {lid} reads its values from it"))
            continue
        body = f.read_bytes()
        content = json.loads(body)
        if not isinstance(content.get("values"), list):
            out.append(("FAIL", f"{ref}.json: no list of values"))
            continue
        if "labels" in content and ("labels" in lens or not isinstance(content["labels"], list)):
            out.append(("FAIL", f"{ref}.json: labels that are not a list, or that lenses.json also has"))
        size = gzip_size(body)
        sizes.append(size)
        if cfg is not None and size > cfg.file_gzip:
            out.append(("FAIL", f"{ref}.json: {size / 1e3:.0f} kB gzipped, over the {cfg.file_gzip / 1e3:.0f} kB of a lens file"))
        if len(body) > FILE_LIMIT:
            out.append(("FAIL", f"{ref}.json: {len(body) / 2**20:.1f} MiB, over the 25 MiB a file can have on Cloudflare Pages"))
    sub = folder / FOLDER
    stray = sorted(p.name for p in sub.glob("*.json") if f"{FOLDER}/{p.stem}" not in expected) if sub.exists() else []
    if stray:
        out.append(("FAIL", f"{FOLDER}/: {len(stray)} files no lens reads ({', '.join(stray[:5])})"))
    if cfg is not None:
        heavy = [l["id"] for l in doc["lenses"] if isinstance(l, dict) and isinstance(l.get("values"), list) and is_lazy(l, cfg)]
        if heavy:
            out.append(("FAIL", f"{FILE}: {heavy} carry values the rule sends to their own file (rebuild)"))
        for name, budget in cfg.budget.items():
            if (folder / name).exists():
                size = gzip_size((folder / name).read_bytes())
                out.append(("PASS" if size <= budget else "FAIL",
                            f"{name}: {size / 1e3:.0f} kB gzipped, budget {budget / 1e3:.0f} kB"))
    for name in [FILE, *(lang.overlay_name(FILE, code) for code in active().langs[1:])]:
        if (folder / name).exists() and (folder / name).stat().st_size > FILE_LIMIT:
            out.append(("FAIL", f"{name}: over the 25 MiB a file can have on Cloudflare Pages"))
    if lazy and not any(level == "FAIL" for level, _ in out):
        out.append(("PASS", f"{len(lazy)} lens files, {sum(sizes) / 1e3:.0f} kB gzipped in all, the largest "
                            f"{max(sizes) / 1e3:.1f} kB"))
    return out
